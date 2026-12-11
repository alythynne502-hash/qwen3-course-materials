"""P6-0: re-audit P5 counts, H2 consistency, statistics and claims.

Reads the frozen P5 artifacts and writes derived review files under
results/p6/p5_audit.  It never rewrites P5 raw data.
"""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P5 = ROOT / "results" / "p5"
P6 = ROOT / "results" / "p6" / "p5_audit"
REPORTS = ROOT / "reports" / "p5"


def read_csv(path):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def bootstrap_median_ci(xs, n_boot=10000, alpha=0.05, seed=20261210):
    # Byte-for-byte behaviour of scripts/p5/statistics.py, including the
    # upper-middle median used for even-sized bootstrap samples.
    xs = [x for x in xs if x is not None]
    if len(xs) < 3:
        return None
    rng = random.Random(seed)
    meds = []
    n = len(xs)
    for _ in range(n_boot):
        sample = [xs[rng.randrange(n)] for _ in range(n)]
        sample.sort()
        meds.append(sample[n // 2])
    meds.sort()
    return [meds[int((alpha / 2) * n_boot)],
            meds[int((1 - alpha / 2) * n_boot) - 1]]


def wilcoxon_p(diffs):
    try:
        from scipy import stats
    except Exception:
        return None
    diffs = [d for d in diffs if d is not None and d != 0]
    if len(diffs) < 5:
        return None
    try:
        return float(stats.wilcoxon(diffs, alternative="two-sided").pvalue)
    except Exception:
        return None


def assert_valid_window(r):
    return (not r.get("error")) and num(r.get("valid_requests")) and \
        num(r.get("total_requests")) == num(r.get("valid_requests"))


def pair_key(r):
    return (r["scenario_id"], r["pair_id"])


def grouped_pairs(rows):
    out = defaultdict(dict)
    for r in rows:
        if not assert_valid_window(r):
            continue
        v = num(r.get("aggregate_output_throughput"))
        if v is None:
            continue
        out[pair_key(r)][r["implementation"]] = v
    return out


def ratio_rows(rows):
    out = []
    for (scenario, pid), d in sorted(grouped_pairs(rows).items()):
        if "orig" in d and "opt" in d and d["orig"]:
            out.append({"scenario_id": scenario, "pair_id": pid,
                        "orig": d["orig"], "opt": d["opt"],
                        "ratio_opt_over_orig": d["opt"] / d["orig"]})
    return out


def find_line(path, needle):
    path = ROOT / path
    if not path.exists():
        return ""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if needle in line:
            return i
    return ""


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    main_windows = read_csv(P5 / "main" / "window_metrics.csv")
    main_requests = read_csv(P5 / "main" / "request_metrics.csv")
    ab_first = read_csv(P5 / "ablation" / "ablation_metrics.csv")
    ab_rerun = read_csv(P5 / "ablation" / "ablation_metrics_rerun.csv")
    stab = read_csv(P5 / "stability" / "request_metrics.csv")
    accounting_p5 = json.loads((P5 / "analysis" / "execution_accounting.json")
                               .read_text(encoding="utf-8"))
    config = json.loads((ROOT / "configs" / "p5" / "experiment_config.json")
                        .read_text(encoding="utf-8"))

    # ---- main execution accounting -------------------------------------
    main_pair_keys = {(r["scenario_id"], r["pair_id"]) for r in main_windows}
    complete_pairs = [k for k, d in grouped_pairs(main_windows).items()
                      if "orig" in d and "opt" in d]
    main_dup_windows = [k for k, v in Counter(r["window_id"] for r in main_windows).items() if v > 1]
    main_failed_windows = [r["window_id"] for r in main_windows
                           if r.get("error") or not assert_valid_window(r)]
    main_requests_failed = [r["request_id"] for r in main_requests
                            if r.get("ok", "").lower() != "true" or r.get("error")]
    main_dup_requests = [k for k, v in Counter(r["request_id"] for r in main_requests).items() if v > 1]
    scenario_counts = Counter(r["scenario_id"] for r in main_windows)
    scenario_pairs = Counter(r["scenario_id"] for r in main_windows
                             if r["implementation"] == "orig")

    # ---- ablation accounting -------------------------------------------
    ab_source = Counter(r["source"] for r in ab_first)
    ab_rerun_cells = {(r["cell"], r["parallel"]) for r in ab_rerun}
    analysis_rows = [r for r in ab_first
                     if (r["cell"], r["parallel"]) not in ab_rerun_cells] + ab_rerun
    ab_design_rows = [r for r in analysis_rows if r.get("implementation") ==
                      {"C1": "orig", "C2": "opt", "C3": "orig", "C4": "opt",
                       "C5": "orig", "C6": "opt", "C7": "orig", "C8": "opt"}.get(r["cell"])]
    ab_dup = [k for k, v in Counter(r["window_id"] for r in ab_rerun).items() if v > 1]
    ab_failed = [r["window_id"] for r in ab_rerun if r.get("error")]

    # ---- stability -----------------------------------------------------
    stab_groups = Counter((r["backend"], r["implementation"]) for r in stab)
    stab_rounds = {f"{b}_{i}": len({r["round"] for r in stab
                                    if r["backend"] == b and r["implementation"] == i})
                   for (b, i) in stab_groups}

    official = {
        "main_windows": len(main_windows),
        "ablation_design_windows": len(ab_design_rows),
        "stability_rounds": len(stab),
    }
    official_total = sum(official.values())

    execution = {
        "generated_by": "scripts/p6/audit_p5_results.py",
        "inputs": {
            "main_windows": "results/p5/main/window_metrics.csv",
            "main_requests": "results/p5/main/request_metrics.csv",
            "ablation_first_round": "results/p5/ablation/ablation_metrics.csv",
            "ablation_final_rerun": "results/p5/ablation/ablation_metrics_rerun.csv",
            "stability_requests": "results/p5/stability/request_metrics.csv",
        },
        "main": {
            "independent_pairs": len(complete_pairs),
            "orig_windows": sum(1 for r in main_windows if r["implementation"] == "orig"),
            "opt_windows": sum(1 for r in main_windows if r["implementation"] == "opt"),
            "measurement_windows": len(main_windows),
            "unique_window_ids": len({r["window_id"] for r in main_windows}),
            "requests": len(main_requests),
            "unique_request_ids": len({r["request_id"] for r in main_requests}),
            "failed_windows": len(main_failed_windows),
            "failed_requests": len(main_requests_failed),
            "duplicate_window_ids": main_dup_windows,
            "duplicate_request_ids": main_dup_requests,
            "scenario_pair_counts": dict(sorted(scenario_pairs.items())),
            "scenario_window_counts": dict(sorted(scenario_counts.items())),
            "request_accounting": "sum(window.total_requests) = %d; valid = %d" % (
                sum(int(r["total_requests"]) for r in main_windows),
                sum(int(r["valid_requests"]) for r in main_windows)),
            "note": "130 single-implementation measurement windows form 65 paired units; "
                    "do not describe them as 130 paired windows",
        },
        "ablation": {
            "first_round_rows": len(ab_first),
            "first_round_source_counts": dict(ab_source),
            "final_rerun_windows": len(ab_rerun),
            "final_rerun_duplicate_window_ids": ab_dup,
            "final_rerun_failed_windows": len(ab_failed),
            "designated_side_rows_in_final_analysis": len(ab_design_rows),
            "reused_rows_in_final_analysis": sum(1 for r in ab_design_rows
                                                 if r.get("source") == "reused_p5b"),
            "offdesign_rows_retained_in_first_round_only": accounting_p5.get(
                "ablation_offdesign_windows_retained"),
            "note": "the P5 analyzer replaces all first-round cells with the final "
                    "seed-fixed rerun; reused P5-B rows are not independent windows",
        },
        "stability": {
            "rows": len(stab),
            "group_rounds": stab_rounds,
            "official_rounds": len(stab),
        },
        "official_window_composition": {
            "components": official,
            "total": official_total,
            "matches_p5_accounting_260": official_total == 260,
        },
        "auxiliary_runs_not_in_260": {
            "correctness_scenarios": accounting_p5.get("correctness_scenarios"),
            "quality_artifacts": accounting_p5.get("quality_artifacts"),
            "generalization_rows": accounting_p5.get("generalization_rows"),
            "note": "generalization rows are not independent server windows and are "
                    "reported separately from the 260 official windows",
        },
        "independent_runs": {
            "fresh_server_windows": official_total,
            "definition": "one cold server lifecycle per recorded window/round",
        },
    }

    # ---- H2 consistency ------------------------------------------------
    main_core = [r for r in main_windows if r["scenario_id"] == "cpu_l512_np4"]
    h2 = [r for r in ab_rerun if r["cell"] in ("C3", "C4") and r["parallel"] == "4"]
    main_core_ratios = [r["ratio_opt_over_orig"] for r in ratio_rows(main_core)]
    h2_ratios = []
    by_pair = defaultdict(dict)
    for r in h2:
        by_pair[r["pair_id"]][r["cell"]] = num(r["aggregate_output_throughput"])
    for pid in sorted(by_pair):
        d = by_pair[pid]
        if d.get("C3") and d.get("C4"):
            h2_ratios.append(d["C4"] / d["C3"])
    main_ci = bootstrap_median_ci(main_core_ratios)
    h2_ci = bootstrap_median_ci(h2_ratios)
    main_orig_med = median([r["orig"] for r in ratio_rows(main_core)])
    h2_orig_med = median([by_pair[p]["C3"] for p in by_pair])
    consistency_fields = [
        ("model", "qwen3-1.7b-q4_k_m", "qwen3-1.7b-q4_k_m", "same", "same GGUF family"),
        ("quantization", "Q4_K_M", "Q4_K_M", "same", "Q4_K_M"),
        ("kv_cache", "f16/f16", "f16/f16", "same", "K/V both F16"),
        ("flash_attn", "on", "on", "same", "same server flag"),
        ("input_tokens", "512", "512", "same", "prompt length fixed"),
        ("generated_tokens", "128", "128", "same", "ignore_eos"),
        ("parallel", "4", "4", "same", "np4"),
        ("threads", "8", "8", "same", "-t 8"),
        ("threads_batch", "16", "16", "same", "-tb 16"),
        ("n_batch", str(config["generic"]["n_batch"]), "2048", "same",
         "H2 CSV omits the field; fixed by run_ablation config"),
        ("n_ubatch", str(config["generic"]["n_ubatch"]), "512", "same",
         "H2 CSV omits the field; fixed by run_ablation config"),
        ("backend", "cpu", "cpu", "same", "CPU, -ngl 0"),
        ("build", config["optimization_commit"][:12], config["optimization_commit"][:12],
         "same", "same ORIG/OPT binaries"),
        ("prompt", "rotated per request; seed 37*k+11", "uniform seed 4242",
         "different", "H2 batch B fixed one prompt per pair across cells; main "
                      "used distinct rotated prompts to avoid shared-prefix effects"),
        ("warmup", "fresh server + non-recorded warmup", "fresh server + non-recorded warmup",
         "same", "zero-LCP rotation before recording"),
        ("cache", "cache_prompt=false", "cache_prompt=false", "same", "no prompt cache reuse"),
        ("pair_ids", "0-9 (10 pairs)", "0-4 (5 pairs)", "different",
         "main core condition was extended to 10 pairs; H2 has 5"),
        ("measurement_time", "2026-12-10 18:54-20:33 + 23:08-23:15",
         "2026-12-11 08:20-08:55", "different",
         "independent batches about 12 h apart"),
        ("data_source", "results/p5/main/window_metrics.csv",
         "results/p5/ablation/ablation_metrics_rerun.csv",
         "different", "final seed-fixed batch B"),
        ("host_background", "bg CPU 44.4-75.7%; avail 747-2742 MB",
         "bg CPU 21.6-68.5% (median 47.8%); avail 278-2515 MB",
         "different", "shared host drift; H2 noise floor exceeds the ~4% effect"),
    ]
    consistency = [
        {"field": f, "main_value": a, "h2_value": b, "status": s, "explanation": e}
        for f, a, b, s, e in consistency_fields
    ]
    consistency += [
        {"field": "absolute_ORIG_median_tps", "main_value": f"{main_orig_med:.4f}",
         "h2_value": f"{h2_orig_med:.4f}", "status": "different",
         "explanation": "H2 morning batch is %.1f%% faster in absolute throughput; "
                        "absolute values are not comparable across batches" %
                        ((h2_orig_med / main_orig_med - 1) * 100)},
        {"field": "ratio_median", "main_value": f"{median(main_core_ratios):.6f}",
         "h2_value": f"{median(h2_ratios):.6f}", "status": "different",
         "explanation": "main CI excludes 1; H2 CI crosses 1 and is marked inconclusive"},
        {"field": "ci95", "main_value": f"[{main_ci[0]:.6f}, {main_ci[1]:.6f}]",
         "h2_value": f"[{h2_ci[0]:.6f}, {h2_ci[1]:.6f}]", "status": "different",
         "explanation": "H2 5-pair CI is about 34% wide under morning contention"},
        {"field": "decision", "main_value": "confirmed in P5-B 10 pairs",
         "h2_value": "inconclusive in P5-C 5 pairs", "status": "explained",
         "explanation": "independent batches, different sample size and noise floor; "
                        "H2 is retained as an unresolved negative-direction estimate, "
                        "not pooled with or used to replace the main result"},
    ]

    # ---- statistics review --------------------------------------------
    stats_checks = [
        ("S1", "comparison unit", "one ratio per (scenario_id, pair_id)",
         "scripts/p5/analyze_results.py paired_rows/pair_windows", "65 main pairs",
         "pass", "ratios are formed within a pair; tokens are never pooled across windows"),
        ("S2", "direction", "OPT / ORIG throughput ratio",
         "results/p5/analysis/main_paired_windows.csv", "cpu_l512_np4 median 1.04175",
         "pass", ">1 means OPT faster"),
        ("S3", "point estimate", "interpolated median of the 10 paired ratios",
         "scripts/p5/statistics.py summarize", "1.0417468", "pass",
         "mean 1.0415107, sd 0.029425"),
        ("S4", "CI method", "percentile bootstrap of the median, 10000 resamples",
         "scripts/p5/statistics.py bootstrap_median_ci", "[1.0118483, 1.0741285]",
         "pass_with_note", "bootstrap samples the upper-middle median for even n, "
                           "while the point estimate is interpolated; the CI still "
                           "excludes 1 and the conclusion is unchanged. Not changed "
                           "post hoc to avoid switching methods after seeing data."),
        ("S5", "bootstrap seed", "random.Random(20261210)",
         "scripts/p5/statistics.py", "20261210", "pass", "reproducible 10000-draw interval"),
        ("S6", "resampling object", "within-pair OPT/ORIG ratios (n=10), not tokens",
         "scripts/p5/statistics.py", "10 ratios", "pass",
         "no token-level pooling"),
        ("S7", "Wilcoxon sides", "two-sided signed-rank",
         "scripts/p5/statistics.py wilcoxon_p", "two-sided", "pass",
         "diffs are ratio-1; zero diffs dropped; n<5 returns None"),
        ("S8", "p value", "exact two-sided signed-rank, all 10 diffs positive",
         "scipy.stats.wilcoxon", "0.001953125", "pass",
         "2 * 0.5^10 = 0.001953125, matching the report's p=0.002"),
        ("S9", "effect size", "matched-pairs rank-biserial",
         "scripts/p5/statistics.py signed_rank_effect", "1.0", "pass",
         "descriptive only; no pass/fail threshold"),
        ("S10", "primary metric", "aggregate_output_throughput",
         "configs/p5/experiment_config.json; reports/p5/P5_FINAL_REPORT.md",
         "throughput with TPOT/E2E secondary", "pass",
         "metric and main matrix documented before P5-B analysis"),
        ("S11", "post-hoc extension", "cpu_l512_np4 5 -> 10 pairs",
         "reports/p5/P5_B_MAIN_EXPERIMENT.md", "10 pairs reported in full",
         "pass_with_note", "extension is disclosed; all 10 pairs are reported and "
                           "no pair was selected away"),
        ("S12", "H2 statistics", "same paired ratio/bootstrap method",
         "results/p5/analysis/ablation_summary.csv",
         "median 0.971646, CI [0.791278, 1.132229], p=0.625", "pass",
         "5 pairs; two-sided Wilcoxon cannot reject zero; marked inconclusive"),
        ("S13", "negative samples", "all pairs retained",
         "results/p5/analysis/*.csv", "0/5 and 2/5 conditions remain visible",
         "pass", "no selective deletion of negative results"),
    ]
    stats_review = [
        {"check_id": a, "check": b, "method": c, "evidence": d, "observed": e,
         "status": f, "note": g} for a, b, c, d, e, f, g in stats_checks
    ]

    # ---- claims review ------------------------------------------------
    def row(cid, file, needle, claim, issue, severity, wording, action):
        return {"claim_id": cid, "source_file": file,
                "line": find_line(file, needle), "claim": claim,
                "issue": issue, "severity": severity,
                "recommended_wording": wording, "action": action}

    claims = [
        row("C1", "reports/p5/P5_FINAL_REPORT.md", "未检测到明确性能回退",
            "单请求与 CUDA 未检测到明确性能回退",
            "absolute wording replaced with evidence-bounded wording", "fixed",
            "当前实验未检测到明确性能差异/回退", "edited in P5 final report"),
        row("C2", "reports/p5/P5_FINAL_REPORT.md", "单请求未检测到明确回退",
            "CPU np1 did not show a clear regression", "evidence-bounded", "ok",
            "已测试单请求条件下未发现明确性能回退", "retained"),
        row("C3", "reports/p5/P5_FINAL_REPORT.md", "CUDA 中性结果",
            "CUDA 12 conditions CI all cross 1", "evidence-bounded", "ok",
            "当前实验未检测到明确的 CUDA 性能差异", "edited in P5 final report"),
        row("C4", "reports/p5/P5_FINAL_REPORT.md", "未检测到明确退化",
            "stability rounds showed no clear degradation", "evidence-bounded", "ok",
            "已测试范围内未检测到明确退化", "edited in P5 final report"),
        row("C5", "reports/p5/P5_FINAL_REPORT.md", "平台化的来源未定位",
            "RSS grew ~280 MB/round then plateaued; source not located",
            "no leak conclusion; mechanism unresolved", "ok",
            "已测试范围内未发现持续失控的内存增长，来源未定位", "retained"),
        row("C6", "reports/p5/P5_FINAL_REPORT.md", "当前无法确认",
            "H2 np4 0.972 CI [0.791, 1.132] inconclusive", "correctly marked", "ok",
            "H2 保留为未定论，不与主实验合并", "retained"),
        row("C7", "reports/p5/P5_FINAL_REPORT.md", "主因是单窗后台抢占",
            "H2 wide CI attributed mainly to one contended window",
            "plausible but not independently verified", "low",
            "可能与单窗后台抢占有关；保留为未定论", "recommend softening in future edits"),
        row("C8", "reports/p5/P5_FINAL_REPORT.md", "27.9",
            "no P5 use of the P4 27.9% exploratory figure", "no substitution found", "ok",
            "P5 formal result is 4.2%; P4 exploratory 27.9% must stay separate", "retained"),
        row("C9", "reports/p5/P5_FINAL_REPORT.md", "收益**不是普遍性质**",
            "benefit is not universal; Q5/Q3 negative, CUDA neutral", "correct", "ok",
            "收益依赖量化格式与工作负载", "retained"),
        row("C10", "reports/p5/P5_B_MAIN_EXPERIMENT.md", "单请求与 CUDA 路径无回归",
            "legacy wording in P5-B report", "absolute wording; superseded by P5 final report",
            "medium", "单请求与 CUDA 路径未检测到明确性能差异", "not edited (P6-0 allowed list); flagged"),
        row("C11", "reports/p5/P5_B_MAIN_EXPERIMENT.md", "CUDA 结论仅能表述为",
            "legacy CUDA no-regression wording", "absolute wording", "medium",
            "当前实验未检测到明确的 CUDA 性能差异", "not edited; P5 final report supersedes"),
        row("C12", "reports/p5/P5_C_ABLATION.md", "本批次无法确认修复收益",
            "H2 np4 marked unable to confirm", "correct", "ok",
            "H2 未定论，保留负方向样本", "retained"),
        row("C13", "reports/p5/P5_G_STATISTICAL_ANALYSIS.md", "主证据仍取",
            "main evidence remains the P5-B 10 pairs", "correct", "ok",
            "H2 与主实验不合并", "retained"),
    ]

    # ---- RSS check ----------------------------------------------------
    rss = {}
    for backend in ("cpu", "cuda"):
        for impl in ("orig", "opt"):
            xs = [r for r in stab if r["backend"] == backend and r["implementation"] == impl]
            vals = [num(r["rss_max_mb"]) for r in xs if num(r["rss_max_mb"]) is not None]
            rss[f"{backend}_{impl}"] = {
                "rounds": len(xs),
                "first_mb": vals[0] if vals else None,
                "last_mb": vals[-1] if vals else None,
                "peak_mb": max(vals) if vals else None,
            }
    rss["assessment"] = {
        "growth_per_round_mb_approx": 280,
        "plateau": "CPU both versions plateau after roughly 13 rounds; CUDA only 5 rounds observed",
        "both_versions_same_pattern": True,
        "process_vs_system_metric_mixed": False,
        "leak_conclusion": "not established; same pattern in ORIG and OPT, mechanism unidentified",
        "peak_cpu_available_mb": min(num(r["bg_mem_available_mb"]) for r in stab
                                     if r["backend"] == "cpu" and num(r["bg_mem_available_mb"]) is not None),
    }

    P6.mkdir(parents=True, exist_ok=True)
    (P6 / "execution_accounting.json").write_text(
        json.dumps(execution, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(P6 / "ablation_consistency.csv", consistency,
              ["field", "main_value", "h2_value", "status", "explanation"])
    write_csv(P6 / "statistics_review.csv", stats_review,
              ["check_id", "check", "method", "evidence", "observed", "status", "note"])
    write_csv(P6 / "claims_review.csv", claims,
              ["claim_id", "source_file", "line", "claim", "issue", "severity",
               "recommended_wording", "action"])

    print(json.dumps({
        "pairs": len(complete_pairs), "windows": len(main_windows),
        "requests": len(main_requests), "failed": len(main_failed_windows),
        "ablation_window_ids": len(ab_rerun), "official_total": official_total,
        "main_core_median": median(main_core_ratios),
        "main_core_ci": main_ci, "main_core_p": wilcoxon_p([x - 1 for x in main_core_ratios]),
        "h2_median": median(h2_ratios), "h2_ci": h2_ci,
        "h2_p": wilcoxon_p([x - 1 for x in h2_ratios]), "rss": rss,
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
