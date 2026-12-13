#!/usr/bin/env python3
"""Build reports/p7/figure_index.csv for the P7 paper figures.

The index is declarative: each row records the figure path, the audited data
source, the source commit, the generation script and the known limitations.
A lightweight verification pass checks that every referenced figure exists.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "p7" / "figure_index.csv"

GF = "scripts/p7/generate_paper_figures.py"
MF = "scripts/p7/generate_mechanism_figures.py"

FILES = {
    "Fig01": "Fig01_cpu_cuda_prefill_decode",
    "Fig02": "Fig02_cpu_thread_scaling",
    "Fig03": "Fig03_core_type_comparison",
    "Fig04": "Fig04_gpu_offload",
    "Fig05": "Fig05_context_depth_decode",
    "Fig06": "Fig06_memory_pcie_bandwidth",
    "Fig07": "Fig07_weight_quantization_size",
    "Fig08": "Fig08_weight_quantization_performance",
    "Fig09": "Fig09_weight_quantization_ppl",
    "Fig10": "Fig10_kv_capacity",
    "Fig11": "Fig11_kv_quantization_performance",
    "Fig12": "Fig12_quantization_tradeoff",
    "Fig13": "Fig13_p4_e7_exploratory",
    "Fig14": "Fig14_p5_cpu_throughput",
    "Fig15": "Fig15_p5_tpot_e2e",
    "Fig16": "Fig16_p5_ratio_forest",
    "Fig17": "Fig17_p5_ablation",
    "Fig18": "Fig18_p5_generalization_negative",
    "Fig19": "Fig19_p5_stability",
    "Fig20": "Fig20_p6_reproduction",
    "Fig21": "Fig21_p5_p6_evidence_comparison",
    "Mech01": "mechanism/Mech01_cpu_gpu_architecture",
    "Mech02": "mechanism/Mech02_prefill_decode",
    "Mech03": "mechanism/Mech03_threadpool_selection",
    "Mech04": "mechanism/Mech04_p6_predicate",
    "Mech05": "mechanism/Mech05_p6_call_path",
    "Mech06": "mechanism/Mech06_research_flow",
}


def row(fid, title, source_files, phase, commit, script, metric, unit, n, evidence, limits):
    stem = FILES[fid]
    return {
        "figure_id": fid,
        "title": title,
        "figure_path": f"figures/p7/{stem}.svg",
        "png_path": f"figures/p7/{stem}.png",
        "source_files": source_files,
        "source_phase": phase,
        "source_commit": commit,
        "generation_script": script,
        "metric": metric,
        "unit": unit,
        "sample_count": n,
        "evidence_type": evidence,
        "limitations": limits,
    }


ROWS = [
    row("Fig01", "CPU vs CUDA prefill/decode throughput (same batch)",
        "results/p2/reference/repeat1/reference_results.csv", "P2", "9a278b02b", GF,
        "throughput", "tokens/s", "5 repeats per condition", "ARCHITECTURE_MEASUREMENT",
        "Non-paired desktop measurements; no CI; CPU and CUDA use different operator paths; limited to tested models/batches."),
    row("Fig02", "CPU thread count vs inference throughput",
        "results/p2/cpu/thread_scaling.csv", "P2", "9a278b02b", GF,
        "throughput", "tokens/s", "5 repeats per thread count", "ARCHITECTURE_MEASUREMENT",
        "Peak location varies by model and phase; no paired test; not a linear-scaling claim."),
    row("Fig03", "P-core / E-core / mixed affinity comparison (1.7B)",
        "results/p2/cpu/core_type_comparison.csv", "P2", "9a278b02b", GF,
        "throughput", "tokens/s", "5 repeats per affinity", "ARCHITECTURE_MEASUREMENT",
        "Affinity labels follow the experiment configuration; other CPUs may differ."),
    row("Fig04", "GPU offload vs inference throughput (1.7B Q4_K_M)",
        "results/p2/offload/offload_results.csv", "P2", "9a278b02b", GF,
        "throughput", "tokens/s", "5 repeats per ngl", "ARCHITECTURE_MEASUREMENT",
        "ngl values are layer counts, not a continuous model of offload cost; no PCIe counters."),
    row("Fig05", "Context depth vs decode throughput (1.7B Q4_K_M)",
        "results/p2/context/decode_depth_results.csv", "P2", "9a278b02b", GF,
        "throughput", "tokens/s", "5 repeats per depth", "ARCHITECTURE_MEASUREMENT",
        "Depth effects include KV access and scheduling; no kernel-level attribution."),
    row("Fig06", "Measured memory, VRAM and PCIe bandwidth",
        "results/p2/microbench/cpu_memory_bandwidth.csv; results/p2/microbench/gpu_memory_bandwidth.csv; results/p2/microbench/pcie_bandwidth.csv",
        "P2", "9a278b02b", GF, "effective_bandwidth", "GB/s", "CPU 5; GPU 15; PCIe 15", "ARCHITECTURE_MEASUREMENT",
        "Panels use different bench protocols; microbenchmark values are empirical references, not hard bounds."),
    row("Fig07", "Model size by weight quantization (1.7B)",
        "results/p3/storage/model_storage.csv", "P3", "9a278b02b", GF,
        "file_size; effective_tensor_bpw", "MiB; bits/weight", "1 file per quantization", "CONFIGURATION_COMPARISON",
        "File size is not runtime peak memory; only qwen3-1.7b rows are plotted; one model only."),
    row("Fig08", "Weight quantization vs decode throughput",
        "results/p3/analysis/weight_summary.csv", "P3", "9a278b02b", GF,
        "throughput", "tokens/s", "3 repeats per condition", "CONFIGURATION_COMPARISON",
        "Only tested CPU/CUDA configurations; performance is non-monotonic with bit width."),
    row("Fig09", "Weight quantization vs perplexity (1.7B)",
        "results/p3/quality/weight_perplexity.csv", "P3", "9a278b02b", GF,
        "perplexity", "ppl", "1 run per quantization", "CONFIGURATION_COMPARISON",
        "P3 PPL protocol; only qwen3-1.7b rows are plotted; cannot be mixed with P5 PPL; single run, no CI."),
    row("Fig10", "KV cache capacity vs context length",
        "results/p3/kv/kv_capacity_results.csv", "P3", "9a278b02b", GF,
        "actual_kv_bytes", "MiB", "1 per context/KV combination", "CONFIGURATION_COMPARISON",
        "Capacity depends on model shape and implementation; not a throughput claim."),
    row("Fig11", "KV cache quantization vs decode throughput",
        "results/p3/analysis/kv_summary.csv", "P3", "9a278b02b", GF,
        "throughput", "tokens/s", "3 repeats per condition", "CONFIGURATION_COMPARISON",
        "Only tested KV combinations; Q4_0 quality cost is shown separately in P3 PPL."),
    row("Fig12", "Quantization performance-size trade-off (quality shown separately)",
        "results/p3/storage/model_storage.csv; results/p3/quality/weight_perplexity.csv; results/p3/analysis/weight_summary.csv; results/p3/analysis/pareto_front.csv",
        "P3", "9a278b02b", GF, "file_size; throughput; pareto_optimal", "MiB; tokens/s; boolean",
        "3 perf repeats; 1 PPL; 1 size per quantization", "CONFIGURATION_COMPARISON",
        "Pareto is conditional on the tested model/backend/protocol; only qwen3-1.7b rows are plotted; quality is not encoded in bubble size."),
    row("Fig13", "P4 E7 exploratory throughput ratios",
        "results/p4/e7/processed/summary.json", "P4", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "total_throughput_ratio_opt_over_orig", "ratio", "5 repeats per side", "EXPLORATORY",
        "EXPLORATORY only; no CI, no formal paired test; +27.9% must not be presented as final benefit."),
    row("Fig14", "P5 formal CPU throughput: ORIG vs OPT (panels have separate scales)",
        "results/p5/analysis/main_summary.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "throughput", "tokens/s", "5-10 paired units per condition", "FORMAL_PAIRED_EXPERIMENT",
        "CPU only; panel scales differ; absolute values are not comparable across input lengths."),
    row("Fig15", "P5 formal TPOT and E2E latency reductions",
        "results/p5/analysis/main_summary.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "tpot_reduction; e2e_reduction", "percent", "5-10 paired units per condition", "FORMAL_PAIRED_EXPERIMENT",
        "Derived from paired summaries; only the tested CPU/CUDA conditions."),
    row("Fig16", "P5 formal throughput ratios with 95% CI",
        "results/p5/analysis/main_summary.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "throughput_ratio_opt_over_orig", "ratio", "5-10 paired units per condition", "FORMAL_PAIRED_EXPERIMENT",
        "CI is bootstrap median; conditions remain separate; no pooled estimate across backends."),
    row("Fig17", "P5 H1-H4 thread-configuration ablation (H2 = t8/tb16, H3 = t16/tb8)",
        "results/p7/reconciliation/p5_ablation_recomputed.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "throughput_ratio", "ratio", "5 pairs per cell", "ABLATION",
        "np1 and np4 shown separately; not pooled; offline recompute from 80-row batch-B data."),
    row("Fig18", "P5 extended-condition results, including negative findings",
        "results/p5/analysis/generalization_summary.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "throughput_ratio_opt_over_orig", "ratio", "5 pairs; 3 for KV/offload", "FORMAL_PAIRED_EXPERIMENT",
        "Extended conditions remain separate; negative and neutral results are retained; no pooled effect."),
    row("Fig19", "P5 stability rounds (separate backend scales)",
        "results/p5/stability/request_metrics.csv", "P5", "9a278b02b (ORIG) / 8326f614d (OPT)", GF,
        "aggregate_output_throughput", "tokens/s", "CPU 20 rounds; CUDA 5 rounds", "FORMAL_PAIRED_EXPERIMENT",
        "Stability rounds are not a new formal pairing; CPU/CUDA use separate axes; raw rounds, no smoothing."),
    row("Fig20", "P6 independent reproduction (PM1-PM3)",
        "results/p6/reproduction/derived/p6_performance_summary.csv", "P6",
        "51b2562cd / 8f85082d2 (PM1,PM2); 9a278b02b / 8326f614d (PM3)", GF,
        "throughput; throughput_ratio", "tokens/s; ratio", "PM1 3; PM2 1; PM3 1", "INDEPENDENT_REPRODUCTION",
        "PM1 only has a 95% CI; PM2/PM3 are single pairs and have no error bars; no P5 pooling; not upstream merged."),
    row("Fig21", "P5 vs P6 evidence side by side (no combined statistic)",
        "results/p5/analysis/main_summary.csv; results/p6/reproduction/derived/p6_performance_summary.csv",
        "P5,P6", "P5: 9a278b02b / 8326f614d; P6: 51b2562cd / 8f85082d2 and 9a278b02b / 8326f614d", GF,
        "throughput_ratio", "ratio", "P5 10 pairs; P6 3/1/1",
        "FORMAL_PAIRED_EXPERIMENT + INDEPENDENT_REPRODUCTION",
        "No pooled statistic; separate panels; PM2/PM3 point-only; P6 does not confirm the P5 4.2% gain."),
    row("Mech01", "CPU-GPU heterogeneous inference architecture",
        "llama.cpp/src/llama.cpp; llama.cpp/src/llama-context.cpp; llama.cpp/src/llama-batch.cpp; ggml backend scheduler",
        "P1-P7 synthesis", "9a278b02b; 8326f614d; 8f85082d2", MF, "schematic", "NA", "NA", "SOURCE_PATH",
        "Schematic flow; not a performance measurement; not every operator executes on both devices."),
    row("Mech02", "Prefill and decode mechanism",
        "llama.cpp/src/llama-context.cpp; llama.cpp/src/llama-batch.cpp", "P1-P7 synthesis",
        "9a278b02b; 8326f614d; 8f85082d2", MF, "schematic", "NA", "NA", "MECHANISM",
        "Mechanism illustration only; actual bottleneck depends on model, quantization, backend and batch size."),
    row("Mech03", "Original and P5 candidate thread-pool selection",
        "llama.cpp/src/llama-context.cpp:1883-1884", "P4,P5", "9a278b02b; 8326f614d", MF,
        "schematic", "NA", "NA", "SOURCE_PATH",
        "Schematic; line numbers from the course worktree; P5 candidate is not upstream."),
    row("Mech04", "P6 final predicate and shared-sequence boundary",
        "llama-p6-pr/src/llama-batch.h:38-39; llama-p6-pr/src/llama-batch.cpp:1062; llama-p6-pr/tests/test-batch-alloc.cpp:751-833",
        "P6", "8f85082d2", MF, "schematic", "NA", "3 native-test examples", "SOURCE_PATH + NATIVE_TEST",
        "Examples are ubatch-level native tests, not end-to-end server traces; they show pool selection, not output correctness."),
    row("Mech05", "P6 production call path",
        "llama-p6-pr/src/llama-context.cpp:2152,2281,2372,1822,1878,3145; llama-p6-pr/src/llama-kv-cache.cpp:738,747; llama-p6-pr/src/llama-batch.cpp:981,1062",
        "P6", "8f85082d2", MF, "schematic", "NA", "NA", "SOURCE_PATH",
        "Schematic call path; names are real source symbols; line numbers refer to the P6 worktree."),
    row("Mech06", "P1-P7 research and experiment flow",
        "reports/p1..p6; reports/p7; results/p1..p6", "P1-P7",
        "9a278b02b; 8326f614d; 51b2562cd; 8f85082d2", MF, "schematic", "NA", "NA", "MECHANISM",
        "Methodological flow, not a timeline; P4 EXPLORATORY, P5 formal, P6 independent reproduction remain separate."),
]

FIELDS = [
    "figure_id", "title", "figure_path", "png_path", "source_files", "source_phase",
    "source_commit", "generation_script", "metric", "unit", "sample_count",
    "evidence_type", "limitations",
]


def main() -> None:
    missing = []
    for r in ROWS:
        for key in ("figure_path", "png_path"):
            if not (ROOT / r[key]).is_file():
                missing.append(r[key])
    if missing:
        raise SystemExit("missing figures: " + ", ".join(missing))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(ROWS)
    print(f"wrote {OUT.relative_to(ROOT)} rows={len(ROWS)}")


if __name__ == "__main__":
    main()
