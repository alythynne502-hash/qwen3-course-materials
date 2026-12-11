"""Export verified paper assets from existing P1-P6 analysis files.

The exporter never re-runs experiments. It only reads existing CSVs/JSONs,
normalises the fields needed for the paper package, and records the source
file, statistic, sample size, reference/optimised groups and evidence limit.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "results" / "p6" / "paper_assets"

BASE_FIELDS = [
    "asset_id", "stage", "experiment", "condition_id", "model", "backend",
    "quantization", "kv_variant", "workload", "metric", "value", "unit",
    "n", "reference_group", "optimized_group", "statistic", "source_file",
    "evidence_limit", "notes",
]

P3_EVIDENCE = ("shared machine, no isolated CPU/GPU; three independent process "
               "passes; medians used, CUDA round-to-round CV can be high")
P5_EVIDENCE = ("single Windows host, non-isolated; paired ORIG/OPT windows with "
               "alternating order; P5 main gain is conditional on workload")
P6_EVIDENCE = ("newest-upstream comparison; PM1 has three pairs, PM2/PM3 one pair; "
               "not merged with P5 course-pair statistics")


def read_csv(rel):
    path = ROOT / rel
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fields})


def num(value, default=""):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def p2_throughput(rows, condition_id, test_type):
    for row in rows:
        if row["condition_id"] == condition_id and row["test_type"] == test_type:
            return row
    raise KeyError(f"missing P2 row {condition_id} {test_type}")


def export_architecture(out):
    rows = read_csv("results/p2/analysis/performance_comparison.csv")
    picks = [
        ("d1_17b_t1", "pp", "CPU thread scaling"),
        ("d1_17b_t1", "tg", "CPU thread scaling"),
        ("d1_17b_t6", "pp", "CPU thread scaling"),
        ("d1_17b_t6", "tg", "CPU thread scaling"),
        ("d1_17b_t8", "pp", "CPU thread scaling"),
        ("d1_17b_t8", "tg", "CPU thread scaling"),
        ("d1_17b_t16", "pp", "CPU thread scaling"),
        ("d1_17b_t16", "tg", "CPU thread scaling"),
        ("e1_17b_ngl0", "pp", "GPU offload"),
        ("e1_17b_ngl0", "tg", "GPU offload"),
        ("e1_17b_ngl8", "pp", "GPU offload"),
        ("e1_17b_ngl8", "tg", "GPU offload"),
        ("e1_17b_ngl99", "pp", "GPU offload"),
        ("e1_17b_ngl99", "tg", "GPU offload"),
        ("f1_17b_ngl0_p128", "pp", "Prefill length"),
        ("f1_17b_ngl0_p4096", "pp", "Prefill length"),
        ("f1_17b_ngl99_p128", "pp", "Prefill length"),
        ("f1_17b_ngl99_p4096", "pp", "Prefill length"),
        ("f2_17b_cpu_ngl0_d128", "tg", "Decode depth"),
        ("f2_17b_cpu_ngl0_d4096", "tg", "Decode depth"),
        ("f2_17b_cuda_ngl99_d128", "tg", "Decode depth"),
        ("f2_17b_cuda_ngl99_d4096", "tg", "Decode depth"),
    ]
    out_rows = []
    for cid, test, experiment in picks:
        src = p2_throughput(rows, cid, test)
        backend = "CPU" if cid.startswith(("d1_", "f1_")) or "_cpu_" in cid else "CUDA"
        out_rows.append({
            "asset_id": f"arch-{cid}-{test}",
            "stage": "P2",
            "experiment": experiment,
            "condition_id": cid,
            "model": src.get("model_id", "qwen3-1.7b"),
            "backend": backend,
            "quantization": "Q4_K_M",
            "kv_variant": "f16/f16",
            "workload": test,
            "metric": "throughput",
            "value": src["value"],
            "unit": "tokens/s",
            "n": "5",
            "reference_group": "",
            "optimized_group": "",
            "statistic": "llama-bench mean of 5 repetitions (single batch)",
            "source_file": "results/p2/analysis/performance_comparison.csv",
            "evidence_limit": ("non-isolated host; shared GPU/CPU load; absolute "
                               "throughput is batch-specific"),
            "notes": src.get("notes", ""),
        })
    write_csv(out / "architecture_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_weight(out):
    rows = read_csv("results/p3/analysis/weight_summary.csv")
    out_rows = []
    for src in rows:
        ref = "F16" if src["quantization"] != "F16" else "F16 (self)"
        out_rows.append({
            "asset_id": f"wq-{src['model_id']}-{src['quantization']}-{src['backend']}-{src['workload']}",
            "stage": "P3",
            "experiment": "D1-D3 weight quantization",
            "condition_id": f"{src['model_id']}-{src['quantization']}-{src['backend']}-{src['workload']}",
            "model": src["model_id"],
            "backend": src["backend"],
            "quantization": src["quantization"],
            "kv_variant": "f16/f16",
            "workload": src["workload"],
            "metric": "throughput",
            "value": src["median"],
            "unit": "tokens/s",
            "n": src["passes"],
            "reference_group": ref,
            "optimized_group": src["quantization"],
            "statistic": "median of 3 independent process passes",
            "source_file": "results/p3/analysis/weight_summary.csv",
            "evidence_limit": P3_EVIDENCE,
            "notes": f"sd={src['sd']}; cv={src['cv']}; internal_sd_median={src['internal_sd_median']}",
        })
    write_csv(out / "weight_quantization_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_kv(out):
    rows = read_csv("results/p3/analysis/kv_summary.csv")
    out_rows = []
    for src in rows:
        variant = f"{src['type_k']}/{src['type_v']}"
        ref = "f16/f16" if variant != "f16/f16" else "f16/f16 (self)"
        out_rows.append({
            "asset_id": f"kvq-{src['model_id']}-{src['quantization']}-{src['backend']}-{variant}-{src['workload']}",
            "stage": "P3",
            "experiment": "E1-E4 KV cache quantization",
            "condition_id": f"{src['model_id']}-{src['quantization']}-{src['backend']}-{variant}-{src['workload']}",
            "model": src["model_id"],
            "backend": src["backend"],
            "quantization": src["quantization"],
            "kv_variant": variant,
            "workload": src["workload"],
            "metric": "throughput",
            "value": src["median"],
            "unit": "tokens/s",
            "n": src["passes"],
            "reference_group": ref,
            "optimized_group": variant,
            "statistic": "median of 3 independent process passes",
            "source_file": "results/p3/analysis/kv_summary.csv",
            "evidence_limit": P3_EVIDENCE,
            "notes": f"sd={src['sd']}; cv={src['cv']}; internal_sd_median={src['internal_sd_median']}",
        })
    write_csv(out / "kv_quantization_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_joint(out):
    rows = read_csv("results/p3/joint/interaction_analysis.csv")
    fields = BASE_FIELDS + [
        "t00_f16_f16_ts", "t10_quant_f16_ts", "t01_f16_quant_ts",
        "t11_quant_quant_ts",
    ]
    out_rows = []
    for src in rows:
        out_rows.append({
            "asset_id": f"joint-{src['weight_quantization']}-{src['kv_variant']}-{src['backend']}-d{src['n_depth']}",
            "stage": "P3",
            "experiment": "G joint quantization",
            "condition_id": f"{src['weight_quantization']}+{src['kv_variant']}-{src['backend']}-d{src['n_depth']}",
            "model": "qwen3-1.7b",
            "backend": src["backend"],
            "quantization": src["weight_quantization"],
            "kv_variant": src["kv_variant"],
            "workload": f"tg128_d{src['n_depth']}",
            "metric": "interaction_ratio",
            "value": src["interaction_ratio"],
            "unit": "ratio (dimensionless)",
            "n": "3",
            "reference_group": "F16 weights + F16 KV",
            "optimized_group": f"{src['weight_quantization']} weights + {src['kv_variant']} KV",
            "statistic": "T11*T00/(T10*T01) from median throughputs",
            "source_file": "results/p3/joint/interaction_analysis.csv",
            "evidence_limit": "descriptive interaction only; three process passes; no CI",
            "notes": src.get("note", ""),
            "t00_f16_f16_ts": src["T00_f16_weight_f16_kv_ts"],
            "t10_quant_f16_ts": src["T10_quant_weight_f16_kv_ts"],
            "t01_f16_quant_ts": src["T01_f16_weight_quant_kv_ts"],
            "t11_quant_quant_ts": src["T11_quant_weight_quant_kv_ts"],
        })
    write_csv(out / "joint_quantization_results.csv", out_rows, fields)
    return len(out_rows)


def export_optimization(out):
    out_rows = []
    e7 = json.loads((ROOT / "results/p4/e7/processed/summary.json").read_text(encoding="utf-8"))
    e7_metrics = [
        ("total_throughput", "total_throughput_tps_mean", "tokens/s"),
        ("sum_request_tg_throughput", "sum_request_tg_tps_mean", "tokens/s"),
        ("tpot_ms", "mean_tpot_ms_mean", "ms"),
        ("e2e_ms", "mean_e2e_ms_mean", "ms"),
    ]
    scenarios = sorted({k.split("/")[0] for k in e7})
    for scenario in scenarios:
        orig = e7[f"{scenario}/orig"]
        opt = e7[f"{scenario}/opt"]
        for metric, key, unit in e7_metrics:
            out_rows.append({
                "asset_id": f"p4-e7-{scenario}-{metric}",
                "stage": "P4",
                "experiment": "E7 ORIG/OPT comparison",
                "condition_id": scenario,
                "model": "qwen3-1.7b-q4_k_m",
                "backend": "cpu" if scenario.startswith("cpu") else "cuda",
                "quantization": "Q4_K_M" if "_q8" not in scenario else "Q8_0",
                "kv_variant": "f16/f16",
                "workload": scenario,
                "metric": metric,
                "value": round(float(opt[key]) / float(orig[key]), 6),
                "unit": f"ratio; {unit} per side",
                "n": str(orig.get("reps", 5)),
                "reference_group": "ORIG course build",
                "optimized_group": "OPT P4 patched build",
                "statistic": "ratio of means over 5 interleaved reps",
                "source_file": "results/p4/e7/processed/summary.json",
                "evidence_limit": ("sequential residency; np4 TTFT confounded by "
                                   "admission order; CUDA Q8 single-window variance"),
                "notes": f"orig={orig[key]}; opt={opt[key]}",
            })

    main = read_csv("results/p5/analysis/main_summary.csv")
    for src in main:
        sid = src["scenario_id"]
        pairs = src["n_pairs"]
        latency = [
            ("tpot_ms", "tpot_reduction_pct_median"),
            ("e2e_ms", "e2e_reduction_pct_median"),
            ("ttft_ms", "ttft_reduction_pct_median"),
        ]
        out_rows.append({
            "asset_id": f"p5-main-{sid}-throughput",
            "stage": "P5",
            "experiment": "P5-B main experiment",
            "condition_id": sid,
            "model": "qwen3-1.7b-q4_k_m",
            "backend": "cpu" if sid.startswith("cpu_") else "cuda",
            "quantization": "Q4_K_M",
            "kv_variant": "f16/f16",
            "workload": sid,
            "metric": "aggregate_output_throughput",
            "value": src["ratio_median"],
            "unit": "ratio OPT/ORIG",
            "n": pairs,
            "reference_group": "ORIG",
            "optimized_group": "OPT",
            "statistic": "median paired ratio; bootstrap 95% CI",
            "source_file": "results/p5/analysis/main_summary.csv",
            "evidence_limit": P5_EVIDENCE,
            "notes": (f"CI=[{src['ci95_low']}, {src['ci95_high']}]; "
                      f"positive={src['pairs_positive']}; wilcoxon_p={src['wilcoxon_p']}"),
        })
        for metric, pct_key in latency:
            out_rows.append({
                "asset_id": f"p5-main-{sid}-{metric}",
                "stage": "P5",
                "experiment": "P5-B main experiment",
                "condition_id": sid,
                "model": "qwen3-1.7b-q4_k_m",
                "backend": "cpu" if sid.startswith("cpu_") else "cuda",
                "quantization": "Q4_K_M",
                "kv_variant": "f16/f16",
                "workload": sid,
                "metric": metric,
                "value": round(1.0 - float(src[pct_key]) / 100.0, 6),
                "unit": "ratio OPT/ORIG",
                "n": pairs,
                "reference_group": "ORIG",
                "optimized_group": "OPT",
                "statistic": "ratio derived from median paired reduction percent",
                "source_file": "results/p5/analysis/main_summary.csv",
                "evidence_limit": P5_EVIDENCE,
                "notes": f"reduction_pct_median={src[pct_key]}",
            })
    write_csv(out / "optimization_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_ablation(out):
    rows = read_csv("results/p5/analysis/ablation_hypotheses.csv")
    cell_map = {
        "H1_C2_over_C1": ("C1 ORIG t8/tb8", "C2 OPT t8/tb8"),
        "H1_C8_over_C7": ("C7 ORIG t16/tb16", "C8 OPT t16/tb16"),
        "H2_C4_over_C3": ("C3 ORIG t8/tb16", "C4 OPT t8/tb16"),
        "H3_C6_over_C5": ("C5 ORIG t16/tb8", "C6 OPT t16/tb8"),
        "H4_C1_over_C3": ("C3 ORIG t8/tb16", "C1 ORIG t8/tb8"),
        "H4_C4_over_C1": ("C1 ORIG t8/tb8", "C4 OPT t8/tb16"),
        "H4_C4_over_C7": ("C7 ORIG t16/tb16", "C4 OPT t8/tb16"),
        "interaction_opt_config": ("ORIG config effect", "OPT config effect"),
    }
    out_rows = []
    for src in rows:
        ref, opt = cell_map.get(src["test"], ("", ""))
        out_rows.append({
            "asset_id": f"abl-{src['test']}-np{src['parallel']}",
            "stage": "P5",
            "experiment": "P5-C ablation",
            "condition_id": f"{src['test']}-np{src['parallel']}",
            "model": "qwen3-1.7b-q4_k_m",
            "backend": "cpu",
            "quantization": "Q4_K_M",
            "kv_variant": "f16/f16",
            "workload": f"l512 np{src['parallel']}",
            "metric": "throughput_ratio",
            "value": src["median"],
            "unit": "ratio",
            "n": src["n"],
            "reference_group": ref,
            "optimized_group": opt,
            "statistic": "median paired ratio",
            "source_file": "results/p5/analysis/ablation_hypotheses.csv",
            "evidence_limit": ("np4 H2 CI is very wide due to background contention; "
                               "interaction row is descriptive only"),
            "notes": f"positive={src['positive']}; min={src['min']}; max={src['max']}",
        })
    write_csv(out / "ablation_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_quality(out):
    out_rows = []
    p3 = read_csv("results/p3/analysis/quality_summary.csv")
    for src in p3:
        out_rows.append({
            "asset_id": f"pq-{src['experiment']}-{src['model_id']}-{src['quantization']}-{src['type_k']}-{src['type_v']}-c{src['context']}",
            "stage": "P3",
            "experiment": src["experiment"],
            "condition_id": f"{src['experiment']}-{src['model_id']}-{src['quantization']}-{src['type_k']}/{src['type_v']}-c{src['context']}",
            "model": src["model_id"],
            "backend": "cpu",
            "quantization": src["quantization"],
            "kv_variant": f"{src['type_k']}/{src['type_v']}",
            "workload": f"ppl_c{src['context']}",
            "metric": "perplexity",
            "value": src["ppl"],
            "unit": "PPL",
            "n": src["evaluated_tokens"],
            "reference_group": "F16 weights + F16 KV",
            "optimized_group": f"{src['quantization']} weights + {src['type_k']}/{src['type_v']} KV",
            "statistic": "perplexity; stderr reported in source",
            "source_file": "results/p3/analysis/quality_summary.csv",
            "evidence_limit": "PPL is corpus-specific; no task accuracy benchmark",
            "notes": (f"stderr={src['ppl_stderr']}; relative_change="
                      f"{src['ppl_relative_change']}; nll={src['nll']}"),
        })

    q = json.loads((ROOT / "results/p5/quality/summary.json").read_text(encoding="utf-8"))
    for src in q["e4"]:
        out_rows.append({
            "asset_id": f"pq-e4-{src['condition_id']}-{src['implementation']}",
            "stage": "P5",
            "experiment": "E4 perplexity",
            "condition_id": src["condition_id"],
            "model": src["model"],
            "backend": src["backend"],
            "quantization": "Q4_K_M",
            "kv_variant": f"{src['ctk_requested']}/{src['ctv_requested']}",
            "workload": f"ppl_c{src['ctx_logged']}",
            "metric": "perplexity",
            "value": src["ppl"],
            "unit": "PPL",
            "n": str(src["chunks_logged"]),
            "reference_group": "ORIG same condition",
            "optimized_group": "OPT same condition",
            "statistic": "llama-perplexity PPL",
            "source_file": "results/p5/quality/summary.json",
            "evidence_limit": "same corpus and settings; differences only at fp reduction order",
            "notes": (f"implementation={src['implementation']}; "
                      f"stderr={src['ppl_stderr']}; chunks={src['chunks_logged']}"),
        })
    for src in q["e5"]:
        out_rows.append({
            "asset_id": f"pq-e5-{src['condition_id']}-{src['implementation']}",
            "stage": "P5",
            "experiment": "E5 KV type / FA evidence",
            "condition_id": src["condition_id"],
            "model": "qwen3-1.7b-q4_k_m",
            "backend": "cpu",
            "quantization": "Q4_K_M",
            "kv_variant": f"{src['ctk_requested']}/{src['ctv_requested']}",
            "workload": f"ppl_c{src['ctx_logged']}",
            "metric": "perplexity",
            "value": src["ppl"],
            "unit": "PPL",
            "n": str(src["chunks_logged"]),
            "reference_group": "ORIG f16/f16",
            "optimized_group": f"{src['ctk_requested']}/{src['ctv_requested']}",
            "statistic": "llama-perplexity PPL with logged KV/FA fields",
            "source_file": "results/p5/quality/summary.json",
            "evidence_limit": "PPL only; no generation-quality metric",
            "notes": (f"implementation={src['implementation']}; "
                      f"k_logged={src['k_type_logged']}; v_logged={src['v_type_logged']}; "
                      f"fa_logged={src['flash_attn_logged']}"),
        })
    out_rows.append({
        "asset_id": "pq-e1-greedy",
        "stage": "P5", "experiment": "E1 greedy equality",
        "condition_id": "E1-7prompts-2runs", "model": "qwen3-1.7b-q4_k_m",
        "backend": "cpu", "quantization": "Q4_K_M", "kv_variant": "f16/f16",
        "workload": "7 prompts x 2 runs x 2 builds", "metric": "token_sequence_agreement",
        "value": "1.0", "unit": "fraction", "n": "28",
        "reference_group": "ORIG", "optimized_group": "OPT",
        "statistic": "exact token/text equality",
        "source_file": "results/p5/quality/summary.json",
        "evidence_limit": "greedy decoding only; no sampling distribution test",
        "notes": "28/28 runs equal within and across builds; no empty output/NaN",
    })
    out_rows.append({
        "asset_id": "pq-e2-concurrent",
        "stage": "P5", "experiment": "E2 concurrent equality",
        "condition_id": "E2-np4-5reps-4queues", "model": "qwen3-1.7b-q4_k_m",
        "backend": "cpu", "quantization": "Q4_K_M", "kv_variant": "f16/f16",
        "workload": "np4 5 reps x 4 queues", "metric": "request_pair_agreement",
        "value": "1.0", "unit": "fraction", "n": "20",
        "reference_group": "ORIG", "optimized_group": "OPT",
        "statistic": "exact token equality across implementations",
        "source_file": "results/p5/quality/summary.json",
        "evidence_limit": "prompt rotation means within-side cross-rep equality is not expected",
        "notes": "20/20 request pairs equal; fixed-prompt supplement 12/12 equal",
    })
    e3 = q["e3"]["np4_concurrent"]
    queues = e3["requests"]
    mean_overlap = sum(x["topk"]["mean_topk_overlap"] for x in queues) / len(queues)
    max_logprob = max(x["topk"]["chosen_logprob_max_abs_diff"] for x in queues)
    out_rows.append({
        "asset_id": "pq-e3-top1",
        "stage": "P5", "experiment": "E3 top-k logits",
        "condition_id": "E3-np4-4queues", "model": "qwen3-1.7b-q4_k_m",
        "backend": "cpu", "quantization": "Q4_K_M", "kv_variant": "f16/f16",
        "workload": "np4 4 queues x 32 steps", "metric": "top1_agreement",
        "value": "1.0", "unit": "fraction", "n": str(len(queues)),
        "reference_group": "ORIG", "optimized_group": "OPT",
        "statistic": "per-step top-1 token agreement",
        "source_file": "results/p5/quality/summary.json",
        "evidence_limit": "logprob differences are fp reduction order; not a quality change",
        "notes": (f"mean_top10_overlap={mean_overlap:.6f}; "
                  f"max_chosen_logprob_absdiff={max_logprob:.6g}"),
    })
    write_csv(out / "quality_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


def export_stability(out):
    rows = read_csv("results/p5/analysis/stability_summary.csv")
    out_rows = []
    for src in rows:
        out_rows.append({
            "asset_id": f"stab-p5-{src['backend']}-{src['implementation']}",
            "stage": "P5",
            "experiment": "P5-F sustained load",
            "condition_id": f"{src['backend']}-{src['implementation']}",
            "model": "qwen3-1.7b-q4_k_m",
            "backend": src["backend"],
            "quantization": "Q4_K_M",
            "kv_variant": "f16/f16",
            "workload": "sustained np4",
            "metric": "median_throughput",
            "value": src["median_tps"],
            "unit": "tokens/s",
            "n": src["rounds"],
            "reference_group": "ORIG" if src["implementation"] == "orig" else "",
            "optimized_group": "OPT" if src["implementation"] == "opt" else "",
            "statistic": "median of rounds; first5/last5 medians in notes",
            "source_file": "results/p5/analysis/stability_summary.csv",
            "evidence_limit": "sequential sides, not paired; CPU RSS grows over rounds",
            "notes": (f"cv={src['cv']}; first5={src['first5_median']}; "
                      f"last5={src['last5_median']}; rss_max_mib={src['rss_max']}"),
        })

    p3 = read_csv("results/p3/analysis/repeatability_summary.csv")
    for src in p3:
        out_rows.append({
            "asset_id": f"rep-p3-{src['scope']}-{src['condition_id']}",
            "stage": "P3",
            "experiment": "repeatability",
            "condition_id": src["condition_id"],
            "model": "qwen3-1.7b",
            "backend": "cpu" if "cpu" in src["condition_id"] else "cuda",
            "quantization": "",
            "kv_variant": "",
            "workload": src["condition_id"],
            "metric": "median_throughput",
            "value": src["median"],
            "unit": "tokens/s",
            "n": src["passes"],
            "reference_group": "",
            "optimized_group": "",
            "statistic": "median of independent process passes",
            "source_file": "results/p3/analysis/repeatability_summary.csv",
            "evidence_limit": "repeatability only; not an ORIG/OPT effect",
            "notes": f"scope={src['scope']}; cv={src['cv']}; sd={src['sd']}",
        })
    write_csv(out / "stability_results.csv", out_rows, BASE_FIELDS)
    return len(out_rows)


P4_FIGURES = {
    "e2_thread_pp.png": ("P4-E2", "CPU prefill thread scaling", "results/p4/e2/processed/thread_scaling.csv"),
    "e2_thread_tg.png": ("P4-E2", "CPU decode thread scaling", "results/p4/e2/processed/thread_scaling.csv"),
    "e2_core_type.png": ("P4-E2", "P/E core and SMT affinity", "results/p4/e2/processed/affinity_results.csv"),
    "e2_pp_tg_combo.png": ("P4-E2", "Prefill/decode thread interaction", "results/p4/e2/processed/pp_tg_comparison.csv"),
    "e2_depth_decode.png": ("P4-E2", "Decode depth at fixed thread settings", "results/p4/e2/processed/context_length.csv"),
    "e5_backend_compare.png": ("P4-E5", "Backend comparison", "results/p4/e5/processed/batch_throughput.csv"),
    "e5_batch_config.png": ("P4-E5", "Batch configuration sweep", "results/p4/e5/processed/batch_throughput.csv"),
    "e5_concurrency_latency.png": ("P4-E5", "Concurrency latency", "results/p4/e5/processed/request_latency.csv"),
    "e5_concurrency_throughput.png": ("P4-E5", "Concurrency throughput", "results/p4/e5/processed/batch_throughput.csv"),
    "e7_throughput.png": ("P4-E7", "ORIG/OPT E7 throughput", "results/p4/e7/processed/e7_rounds.csv"),
    "e7_ttft.png": ("P4-E7", "ORIG/OPT E7 TTFT", "results/p4/e7/processed/e7_rounds.csv"),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_figures(out):
    fields = ["figure_id", "stage", "png_path", "svg_path", "source_file",
              "caption", "n", "bytes", "sha256"]
    rows = []

    p3_manifest = json.loads((ROOT / "results/p3/figures/figure_manifest.json").read_text(encoding="utf-8"))
    for item in p3_manifest["figures"]:
        png = ROOT / "results/p3/figures" / item["figure"]
        source = ROOT / "results/p3" / item["source"]
        rows.append({
            "figure_id": "P3-" + item["figure"].split("_")[0],
            "stage": "P3", "png_path": str(png.relative_to(ROOT)).replace("\\", "/"),
            "svg_path": "",
            "source_file": str(source.relative_to(ROOT)).replace("\\", "/") if source.exists() else "",
            "caption": item["figure"].replace("_", " ").replace(".png", ""),
            "n": "", "bytes": str(png.stat().st_size), "sha256": sha256(png),
        })

    for png in sorted((ROOT / "results/p4/figures").glob("*.png")):
        meta = P4_FIGURES.get(png.name, ("P4", png.stem.replace("_", " "), ""))
        rows.append({
            "figure_id": f"{meta[0]}-{png.stem}", "stage": "P4",
            "png_path": str(png.relative_to(ROOT)).replace("\\", "/"), "svg_path": "",
            "source_file": meta[2], "caption": meta[1], "n": "",
            "bytes": str(png.stat().st_size), "sha256": sha256(png),
        })

    p5_manifest = json.loads((ROOT / "results/p5/figures/figure_manifest.json").read_text(encoding="utf-8"))
    for item in p5_manifest["figures"]:
        png = ROOT / "results/p5/figures" / f"{item['fig']}.png"
        svg = ROOT / "results/p5/figures" / f"{item['fig']}.svg"
        sources = item.get("sources") or []
        rel_source = ""
        if sources:
            try:
                rel_source = str(Path(sources[0]).resolve().relative_to(ROOT)).replace("\\", "/")
            except ValueError:
                rel_source = ""
        rows.append({
            "figure_id": item["fig"], "stage": "P5",
            "png_path": str(png.relative_to(ROOT)).replace("\\", "/"),
            "svg_path": str(svg.relative_to(ROOT)).replace("\\", "/"),
            "source_file": rel_source, "caption": item.get("caption", ""),
            "n": item.get("n", ""), "bytes": str(png.stat().st_size), "sha256": sha256(png),
        })

    p6_manifest = json.loads((ROOT / "results/p6/reproduction/derived/figures/manifest.json").read_text(encoding="utf-8"))
    for item in p6_manifest:
        png = ROOT / "results/p6/reproduction/derived/figures" / f"{item['fig']}.png"
        svg = ROOT / "results/p6/reproduction/derived/figures" / f"{item['fig']}.svg"
        sources = item.get("sources") or []
        rel_source = ""
        if sources:
            try:
                rel_source = str(Path(sources[0]).resolve().relative_to(ROOT)).replace("\\", "/")
            except ValueError:
                rel_source = ""
        rows.append({
            "figure_id": "P6-" + item["fig"], "stage": "P6",
            "png_path": str(png.relative_to(ROOT)).replace("\\", "/"),
            "svg_path": str(svg.relative_to(ROOT)).replace("\\", "/"),
            "source_file": rel_source, "caption": item.get("caption", ""),
            "n": item.get("n", ""), "bytes": str(png.stat().st_size), "sha256": sha256(png),
        })

    write_csv(out / "figure_index.csv", rows, fields)
    return len(rows)


def export_all(out_dir=DEFAULT_OUT):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    counts = {
        "architecture_results.csv": export_architecture(out),
        "weight_quantization_results.csv": export_weight(out),
        "kv_quantization_results.csv": export_kv(out),
        "joint_quantization_results.csv": export_joint(out),
        "optimization_results.csv": export_optimization(out),
        "ablation_results.csv": export_ablation(out),
        "quality_results.csv": export_quality(out),
        "stability_results.csv": export_stability(out),
        "figure_index.csv": export_figures(out),
    }
    return counts


def main(argv=None):
    out = DEFAULT_OUT
    if argv:
        out = Path(argv[0])
    counts = export_all(out)
    print(f"paper assets written to {out}")
    for name, n in counts.items():
        print(f"  {name}: {n} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
