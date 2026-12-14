#!/usr/bin/env python3
"""Build report/meta/final_experiment_summary.csv from audited experiment data.

The script is read-only with respect to P1-P6 results: it reads existing CSVs
and JSON, never rewrites raw or derived experiment data, and emits one summary
table for paper writing. Values that the source data does not support (CI,
p-value, sample count, ...) are written as NA, never as 0.
"""

from __future__ import annotations

import csv
import json
import math
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "report" / "meta" / "final_experiment_summary.csv"

FIELDS = [
    "experiment_id",
    "phase",
    "evidence_type",
    "model",
    "model_revision",
    "backend",
    "source_commit",
    "workload",
    "threads",
    "threads_batch",
    "gpu_layers",
    "weight_quantization",
    "kv_quantization",
    "context_length",
    "parallel_requests",
    "metric",
    "value",
    "unit",
    "sample_count",
    "ci_lower",
    "ci_upper",
    "p_value",
    "source_file",
    "analysis_method",
    "limitations",
]

NA = "NA"

P2_COMMIT = "9a278b02b83d476d7c9758c8c91e32392f896e66"
P4_OPT_COMMIT = "8326f614d1b0c48e64872dface44e1c115128d3a"
P5_PAIR = (
    "9a278b02b83d476d7c9758c8c91e32392f896e66 (ORIG); "
    "8326f614d1b0c48e64872dface44e1c115128d3a (OPT)"
)
P4_PAIR = P5_PAIR
P6_COMMITS = {
    "PM1": "51b2562cd0db941d14dd58b39ccdd84c3ecd1086 (ORIG); "
    "8f85082d29315553268693c570473cdf52484570 (OPT)",
    "PM2": "51b2562cd0db941d14dd58b39ccdd84c3ecd1086 (ORIG); "
    "8f85082d29315553268693c570473cdf52484570 (OPT)",
    "PM3": "9a278b02b83d476d7c9758c8c91e32392f896e66 (ORIG); "
    "8326f614d1b0c48e64872dface44e1c115128d3a (OPT)",
}
REV_P1P2 = {
    "Qwen3-1.7B": "6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4",
    "Qwen3-0.6B": "c9563381d1f8c417cbed52088e96fe687e75f20f",
}
REV_P3P5 = {
    "Qwen3-1.7B": "980712f58bdf09497308d37d0e30b535064cde04",
    "Qwen3-0.6B": "d033240f3f8fbdda767f6c43ba6d856b6871eaa6",
}

LIM_P2 = (
    "单机、单GPU、合成负载；条件为固定线程和批量，换机或换负载不可外推；"
    "5次重复的均值，未构造置信区间"
)
LIM_P3 = (
    "单机、单GPU、WikiText-2 合成评估；3个独立进程的中位数（PPL为单次评估）；"
    "不同模型/后端不可直接横比"
)
LIM_P4 = (
    "探索性E7：5次重复均值，无正式配对检验和置信区间；"
    "只作机制观察，不作收益声明，不得当作正式实验"
)
LIM_P5_MAIN = (
    "CV服务器CPU + RTX 4060 Laptop GPU、合成负载；5对窗口（CPU l512 np4 为10对），"
    "CI为10000次bootstrap中位数95%区间；仅限本机本负载"
)
LIM_P5_GEN = (
    "泛化检查，非正式主实验；5对（KV/offload 3对），bootstrap中位数CI；"
    "部分条件CI很宽，不能作强结论"
)
LIM_P5_ABL = (
    "线程配置消融；5对；离线复算只验证点估计和CI一致性，不表示历史执行成功；"
    "H2 np4当前无法确认，交互项仅描述"
)
LIM_P5_QUAL = (
    "正确性/质量检查；PPL为单次评估，ppl_stderr不是95% CI；"
    "相同PPL不等于全分布等价"
)
LIM_P5_STAB = (
    "稳定性/资源为描述性测量；CPU后台负载和系统级GPU计数可能污染；"
    "不用于因果推断"
)
LIM_P6 = (
    "P6独立复现；PM1仅3对且CI跨1，PM2/PM3各1对无CI，均不应作统计推断；"
    "不得与P5样本合并统计"
)
LIM_P1 = "环境验证，仅证明该机器上构建与基本推理可运行，不代表性能结论"

rows: list[dict[str, str]] = []


def src(path: str) -> str:
    return path.replace("\\", "/")


def fmt(value, sig: int = 10) -> str:
    if value is None:
        return NA
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return NA
        try:
            value = float(text)
        except ValueError:
            return text
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(number):
        return NA
    if number == 0:
        return "0"
    return f"{number:.{sig}g}"


def count(value) -> str:
    if value is None or value == "":
        return NA
    try:
        return str(int(float(value)))
    except (TypeError, ValueError):
        return NA


def read_csv(rel: str) -> list[dict[str, str]]:
    with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def add(**kw) -> None:
    row = {field: NA for field in FIELDS}
    for key, value in kw.items():
        if key not in row:
            raise KeyError(f"unknown field {key}")
        row[key] = NA if value is None or value == "" else str(value)
    rows.append(row)


def model_label(model_id: str) -> str:
    return {
        "qwen3-1.7b": "Qwen3-1.7B",
        "qwen3-0.6b": "Qwen3-0.6B",
    }[model_id]


def cuda_label(backend: str, ngl) -> str:
    if backend == "cpu":
        return "cpu"
    return f"cuda_ngl{int(float(ngl))}"


# ---------------------------------------------------------------- P1
def p1_environment() -> None:
    for case in ("H1", "H2", "H3"):
        data = json.loads(
            (ROOT / f"results/p1/benchmark/{case}_execution.json").read_text(
                encoding="utf-8-sig"
            )
        )
        raw = json.loads(
            (ROOT / f"results/p1/benchmark/{case}_raw.json").read_text(
                encoding="utf-8-sig"
            )
        )
        record = raw[0] if isinstance(raw, list) else raw
        backend = cuda_label(
            "cpu" if data["build_type"] == "cpu" else "cuda",
            data["requested_gpu_layers"],
        )
        ngl = int(data["requested_gpu_layers"])
        for test_type, n_prompt, n_gen in (("pp", 128, 0), ("tg", 0, 32)):
            add(
                experiment_id=f"P1-ENV-{case}-{test_type}",
                phase="P1",
                evidence_type="ENVIRONMENT_VALIDATION",
                model="Qwen3-1.7B",
                model_revision=REV_P1P2["Qwen3-1.7B"],
                backend=backend,
                source_commit=P2_COMMIT,
                workload=f"{test_type}{n_prompt if test_type == 'pp' else n_gen}",
                threads=record.get("n_threads", NA),
                threads_batch=NA,
                gpu_layers=ngl,
                weight_quantization="Q4_K_M",
                kv_quantization=f"{record.get('type_k', 'f16')}/{record.get('type_v', 'f16')}",
                context_length=n_prompt if test_type == "pp" else NA,
                parallel_requests=1,
                metric="throughput",
                value=fmt(record["avg_ts"]),
                unit="t/s",
                sample_count=len(record.get("samples_ts", [])),
                source_file=src(f"results/p1/benchmark/{case}_raw.json"),
                analysis_method="mean_of_3_repetitions",
                limitations=LIM_P1,
            )


# ---------------------------------------------------------------- P2
def p2_reference() -> None:
    rel = "results/p2/reference/repeat1/reference_results.csv"
    for r in read_csv(rel):
        model = model_label(r["model_id"])
        ngl = r["requested_n_gpu_layers"]
        backend = cuda_label(r["backend"], ngl)
        test = r["test_type"]
        n_prompt, n_gen = int(r["n_prompt"]), int(r["n_gen"])
        add(
            experiment_id=f"P2-REF-{model}-{backend}-{test}{n_prompt or n_gen}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model=model,
            model_revision=REV_P1P2[model],
            backend=backend,
            source_commit=r["build_commit"],
            workload=f"{test}{n_prompt if test == 'pp' else n_gen}",
            threads=r["n_threads"],
            threads_batch=NA,
            gpu_layers=ngl,
            weight_quantization="Q4_K_M",
            kv_quantization=f"{r['type_k']}/{r['type_v']}",
            context_length=n_prompt if test == "pp" else NA,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["avg_ts"]),
            unit="t/s",
            sample_count=r["repetitions"],
            source_file=src(rel),
            analysis_method="mean_of_5_repetitions",
            limitations=LIM_P2,
        )


def p2_thread_scaling() -> None:
    rel = "results/p2/cpu/thread_scaling.csv"
    for r in read_csv(rel):
        model = model_label(r["model_id"])
        if model == "Qwen3-0.6B" and r["threads"] not in {"1", "6", "12", "16"}:
            continue
        test = r["test_type"]
        add(
            experiment_id=f"P2-D1-{model}-t{r['threads']}-{test}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model=model,
            model_revision=REV_P1P2[model],
            backend="cpu",
            source_commit=r["build_commit"],
            workload=f"{test}{512 if test == 'pp' else 128}",
            threads=r["threads"],
            threads_batch=NA,
            gpu_layers=0,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=512 if test == "pp" else NA,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["avg_ts"]),
            unit="t/s",
            sample_count=r["repetitions"],
            source_file=src(rel),
            analysis_method="mean_of_5_repetitions",
            limitations=LIM_P2,
        )


def p2_core_types() -> None:
    rel = "results/p2/cpu/core_type_comparison.csv"
    for r in read_csv(rel):
        test = r["test_type"]
        add(
            experiment_id=f"P2-D3-{r['case_id']}-{test}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model="Qwen3-1.7B",
            model_revision=REV_P1P2["Qwen3-1.7B"],
            backend="cpu",
            source_commit=r["build_commit"],
            workload=f"{test}{512 if test == 'pp' else 128}",
            threads=r["threads"],
            threads_batch=NA,
            gpu_layers=0,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=512 if test == "pp" else NA,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["avg_ts"]),
            unit="t/s",
            sample_count=r["repetitions"],
            source_file=src(rel),
            analysis_method="mean_of_5_repetitions",
            limitations=LIM_P2 + "；核心类型由亲和性绑定，仅本机",
        )


def p2_offload() -> None:
    rel = "results/p2/offload/offload_results.csv"
    for r in read_csv(rel):
        if r["model_id"] != "qwen3-1.7b":
            continue
        test = r["test_type"]
        ngl = r["requested_gpu_layers"]
        add(
            experiment_id=f"P2-E1-ngl{ngl}-{test}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model="Qwen3-1.7B",
            model_revision=REV_P1P2["Qwen3-1.7B"],
            backend=f"cuda_ngl{int(float(ngl))}",
            source_commit=r["build_commit"],
            workload=f"{test}{512 if test == 'pp' else 128}",
            threads=r["threads"],
            threads_batch=NA,
            gpu_layers=ngl,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=512 if test == "pp" else NA,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["avg_ts"]),
            unit="t/s",
            sample_count=r["repetitions"],
            source_file=src(rel),
            analysis_method="mean_of_5_repetitions",
            limitations=LIM_P2,
        )


def p2_context() -> None:
    rel = "results/p2/context/decode_depth_results.csv"
    for r in read_csv(rel):
        backend = cuda_label(r["backend"], r["n_gpu_layers"])
        depth = int(r["n_depth"])
        add(
            experiment_id=f"P2-F2-{backend}-d{depth}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model="Qwen3-1.7B",
            model_revision=REV_P1P2["Qwen3-1.7B"],
            backend=backend,
            source_commit=r["build_commit"],
            workload=f"tg128_depth{depth}",
            threads=r["threads"],
            threads_batch=NA,
            gpu_layers=r["n_gpu_layers"],
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=r["requested_context"],
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["avg_ts"]),
            unit="t/s",
            sample_count=r["repetitions"],
            source_file=src(rel),
            analysis_method="mean_of_5_repetitions",
            limitations=LIM_P2 + "；深度递增但其余负载条件不完全独立",
        )


def p2_microbench() -> None:
    cpu_rel = "results/p2/microbench/cpu_memory_bandwidth.csv"
    cpu_rows = read_csv(cpu_rel)
    vals = [
        float(r["effective_bandwidth_gbps"])
        for r in cpu_rows
        if r["operation"] == "triad" and r["threads"] == "4"
    ]
    add(
        experiment_id="P2-MB-CPU-TRIAD-T4",
        phase="P2",
        evidence_type="ARCHITECTURE_MEASUREMENT",
        model=NA,
        model_revision=NA,
        backend="cpu",
        source_commit=P2_COMMIT,
        workload="triad_128MiB",
        threads=4,
        threads_batch=NA,
        gpu_layers=NA,
        weight_quantization=NA,
        kv_quantization=NA,
        context_length=NA,
        parallel_requests=1,
        metric="effective_bandwidth",
        value=fmt(st.median(vals)),
        unit="GB/s",
        sample_count=len(vals),
        source_file=src(cpu_rel),
        analysis_method="median_of_5_repetitions",
        limitations="微基准；不同访问模式下不可直接当模型带宽上限",
    )

    gpu_rel = "results/p2/microbench/gpu_memory_bandwidth.csv"
    gpu_rows = read_csv(gpu_rel)
    vals = [
        float(r["gbps_event"])
        for r in gpu_rows
        if r["test"] == "d2d_triad" and r["size_mib"] == "256.0"
    ]
    add(
        experiment_id="P2-MB-GPU-D2D-TRIAD-256M",
        phase="P2",
        evidence_type="ARCHITECTURE_MEASUREMENT",
        model=NA,
        model_revision=NA,
        backend="cuda",
        source_commit=P2_COMMIT,
        workload="d2d_triad_256MiB",
        threads=NA,
        threads_batch=NA,
        gpu_layers=NA,
        weight_quantization=NA,
        kv_quantization=NA,
        context_length=NA,
        parallel_requests=1,
        metric="effective_bandwidth",
        value=fmt(st.median(vals)),
        unit="GB/s",
        sample_count=len(vals),
        source_file=src(gpu_rel),
        analysis_method="median_of_15_passes",
        limitations="GPU 设备内带宽；event 计时，不与 PCIe 传输混用",
    )

    pcie_rel = "results/p2/microbench/pcie_bandwidth.csv"
    pcie_rows = read_csv(pcie_rel)
    for test in ("h2d_pageable", "h2d_pinned", "d2h_pageable", "d2h_pinned"):
        vals = [
            float(r["gbps_event"])
            for r in pcie_rows
            if r["test"] == test and r["size_mib"] == "256.0"
        ]
        add(
            experiment_id=f"P2-MB-PCIE-{test.upper()}-256M",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model=NA,
            model_revision=NA,
            backend="pcie",
            source_commit=P2_COMMIT,
            workload=f"{test}_256MiB",
            threads=NA,
            threads_batch=NA,
            gpu_layers=NA,
            weight_quantization=NA,
            kv_quantization=NA,
            context_length=NA,
            parallel_requests=1,
            metric="effective_bandwidth",
            value=fmt(st.median(vals)),
            unit="GB/s",
            sample_count=len(vals),
            source_file=src(pcie_rel),
            analysis_method="median_of_15_passes",
            limitations="PCIe 传输微基准；实际推理还受分块和同步开销影响",
        )


def p2_theory() -> None:
    rel = "results/p2/analysis/theory_vs_measurement.csv"
    wanted = {
        ("cpu", "0", "PP512"),
        ("cpu", "0", "TG128_depth0"),
        ("cuda", "99", "PP512"),
        ("cuda", "99", "TG128_depth0"),
    }
    for r in read_csv(rel):
        key = (r["backend"], r["requested_n_gpu_layers"], r["workload_name"])
        if key not in wanted:
            continue
        model = model_label(r["model_id"])
        add(
            experiment_id=f"P2-THEORY-{model_label(r['model_id'])}-{r['backend']}-ngl{r['requested_n_gpu_layers']}-{r['workload_name']}",
            phase="P2",
            evidence_type="ARCHITECTURE_MEASUREMENT",
            model=model,
            model_revision=REV_P1P2[model],
            backend=cuda_label(r["backend"], r["requested_n_gpu_layers"]),
            source_commit=P2_COMMIT,
            workload=r["workload_name"],
            threads=6,
            threads_batch=NA,
            gpu_layers=r["requested_n_gpu_layers"],
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=r["n_prompt"] or NA,
            parallel_requests=1,
            metric="estimated_to_microbenchmark_ratio",
            value=fmt(r["estimated_to_microbenchmark_ratio"]),
            unit="ratio",
            sample_count=NA,
            source_file=src(rel),
            analysis_method="descriptive_roofline_ratio",
            limitations=(
                "理论模型比值而非直接测量；只用于解释量级，不能证明 compute-bound"
                "或 bandwidth-bound，也不能当性能上界"
            ),
        )


# ---------------------------------------------------------------- P3
def p3_storage() -> None:
    rel = "results/p3/storage/model_storage.csv"
    for r in read_csv(rel):
        if r["model_id"] != "qwen3-1.7b":
            continue
        add(
            experiment_id=f"P3-STORAGE-{r['quantization']}-FILE",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=NA,
            source_commit=P2_COMMIT,
            workload="model_storage",
            threads=NA,
            threads_batch=NA,
            gpu_layers=NA,
            weight_quantization=r["quantization"],
            kv_quantization=NA,
            context_length=NA,
            parallel_requests=NA,
            metric="file_size",
            value=fmt(r["file_bytes"]),
            unit="bytes",
            sample_count=1,
            source_file=src(rel),
            analysis_method="gguf_metadata_read",
            limitations="文件字节数；含元数据与对齐，不等于有效张量位宽",
        )
        add(
            experiment_id=f"P3-STORAGE-{r['quantization']}-BPW",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=NA,
            source_commit=P2_COMMIT,
            workload="model_storage",
            threads=NA,
            threads_batch=NA,
            gpu_layers=NA,
            weight_quantization=r["quantization"],
            kv_quantization=NA,
            context_length=NA,
            parallel_requests=NA,
            metric="effective_tensor_bpw",
            value=fmt(r["effective_tensor_bpw"]),
            unit="bits/weight",
            sample_count=1,
            source_file=src(rel),
            analysis_method="tensor_storage_bytes_div_elements",
            limitations="有效张量位宽；嵌入/输出可能保留更高精度",
        )


def p3_weight_performance() -> None:
    rel = "results/p3/analysis/weight_summary.csv"
    for r in read_csv(rel):
        if r["model_id"] != "qwen3-1.7b":
            continue
        workload = r["workload"]
        add(
            experiment_id=f"P3-WEIGHT-{r['quantization']}-{r['backend']}-{workload}",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=r["backend"],
            source_commit=P2_COMMIT,
            workload=workload,
            threads=6,
            threads_batch=NA,
            gpu_layers=99 if r["backend"].startswith("cuda") else 0,
            weight_quantization=r["quantization"],
            kv_quantization="f16/f16",
            context_length=512 if workload == "pp512" else 128,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["median"]),
            unit="t/s",
            sample_count=r["passes"],
            source_file=src(rel),
            analysis_method="median_of_3_process_passes",
            limitations=LIM_P3,
        )


def p3_ppl() -> None:
    wrel = "results/p3/quality/weight_perplexity.csv"
    for r in read_csv(wrel):
        if r["model_id"] != "qwen3-1.7b":
            continue
        add(
            experiment_id=f"P3-PPL-WEIGHT-{r['quantization']}",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend="cuda_ngl99",
            source_commit=P2_COMMIT,
            workload=f"ppl_c{r['context_length']}",
            threads=6,
            threads_batch=NA,
            gpu_layers=99,
            weight_quantization=r["quantization"],
            kv_quantization=f"{r['type_k']}/{r['type_v']}",
            context_length=r["context_length"],
            parallel_requests=1,
            metric="perplexity",
            value=fmt(r["ppl"]),
            unit="ppl",
            sample_count=1,
            source_file=src(wrel),
            analysis_method="single_pass_wikitext2_ppl",
            limitations=LIM_P3,
        )

    krel = "results/p3/quality/kv_perplexity.csv"
    for r in read_csv(krel):
        if r["model_id"] != "qwen3-1.7b":
            continue
        add(
            experiment_id=(
                f"P3-PPL-KV-{r['type_k']}-{r['type_v']}-c{r['context_length']}"
            ),
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend="cuda_ngl99",
            source_commit=P2_COMMIT,
            workload=f"ppl_c{r['context_length']}",
            threads=6,
            threads_batch=NA,
            gpu_layers=99,
            weight_quantization="Q4_K_M",
            kv_quantization=f"{r['type_k']}/{r['type_v']}",
            context_length=r["context_length"],
            parallel_requests=1,
            metric="perplexity",
            value=fmt(r["ppl"]),
            unit="ppl",
            sample_count=1,
            source_file=src(krel),
            analysis_method="single_pass_wikitext2_ppl",
            limitations=LIM_P3,
        )


def p3_kv_capacity() -> None:
    rel = "results/p3/kv/kv_capacity_results.csv"
    for r in read_csv(rel):
        if r["model_id"] != "qwen3-1.7b" or r["backend"] != "cpu":
            continue
        context = int(r["requested_context"])
        k, v = r["key_type_requested"], r["value_type_requested"]
        if context == 4096 or (k == "f16" and v == "f16" and context in (1024, 8192)):
            add(
                experiment_id=f"P3-KVCAP-{k}-{v}-c{context}",
                phase="P3",
                evidence_type="CONFIGURATION_COMPARISON",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend="cpu",
                source_commit=P2_COMMIT,
                workload=f"kv_capacity_c{context}",
                threads=6,
                threads_batch=NA,
                gpu_layers=0,
                weight_quantization="Q4_K_M",
                kv_quantization=f"{k}/{v}",
                context_length=context,
                parallel_requests=1,
                metric="actual_kv_bytes",
                value=fmt(r["actual_kv_bytes"]),
                unit="bytes",
                sample_count=1,
                source_file=src(rel),
                analysis_method="llama_server_kv_buffer_reported",
                limitations="实际 KV 缓冲字节数；含对齐/填充，见 padding 字段",
            )


def p3_kv_performance() -> None:
    rel = "results/p3/analysis/kv_summary.csv"
    for r in read_csv(rel):
        if r["model_id"] != "qwen3-1.7b" or r["n_depth"] != "4096":
            continue
        add(
            experiment_id=f"P3-KVPERF-{r['backend']}-{r['type_k']}-{r['type_v']}",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=r["backend"],
            source_commit=P2_COMMIT,
            workload="tg128_d4096",
            threads=6,
            threads_batch=NA,
            gpu_layers=99 if r["backend"].startswith("cuda") else 0,
            weight_quantization="Q4_K_M",
            kv_quantization=f"{r['type_k']}/{r['type_v']}",
            context_length=4096,
            parallel_requests=1,
            metric="throughput",
            value=fmt(r["median"]),
            unit="t/s",
            sample_count=r["passes"],
            source_file=src(rel),
            analysis_method="median_of_3_process_passes",
            limitations=LIM_P3,
        )


def p3_joint() -> None:
    rel = "results/p3/joint/interaction_analysis.csv"
    for r in read_csv(rel):
        if r["weight_quantization"] != "Q8_0" or r["kv_variant"] != "kv_q8":
            continue
        if r["n_depth"] not in {"512", "4096"}:
            continue
        add(
            experiment_id=f"P3-JOINT-{r['backend']}-d{r['n_depth']}",
            phase="P3",
            evidence_type="CONFIGURATION_COMPARISON",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=r["backend"],
            source_commit=P2_COMMIT,
            workload=f"tg128_d{r['n_depth']}",
            threads=6,
            threads_batch=NA,
            gpu_layers=99 if r["backend"].startswith("cuda") else 0,
            weight_quantization="Q8_0",
            kv_quantization="q8_0/q8_0",
            context_length=r["n_depth"],
            parallel_requests=1,
            metric="interaction_ratio",
            value=fmt(r["interaction_ratio"]),
            unit="ratio",
            sample_count=3,
            source_file=src(rel),
            analysis_method="descriptive_2x2_interaction_ratio",
            limitations="仅描述性交互比；不同时段的进程级中位数，不作因果推断",
        )


def p3_recommendations() -> None:
    rel = "results/p3/analysis/pareto_front.csv"
    for r in read_csv(rel):
        if (
            r["model_id"] == "qwen3-1.7b"
            and r["quantization"] == "Q4_K_M"
            and r["backend"] in {"cpu", "cuda_ngl99"}
            and r["pareto_optimal"] == "True"
        ):
            add(
                experiment_id=f"P3-PARETO-{r['backend']}-Q4_K_M",
                phase="P3",
                evidence_type="CONFIGURATION_COMPARISON",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend=r["backend"],
                source_commit=P2_COMMIT,
                workload="weight_quantization_pareto",
                threads=6,
                threads_batch=NA,
                gpu_layers=99 if r["backend"].startswith("cuda") else 0,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=NA,
                parallel_requests=1,
                metric="pareto_optimal",
                value="1",
                unit="boolean",
                sample_count=NA,
                source_file=src(rel),
                analysis_method="multi_objective_pareto_flag",
                limitations="Pareto 结论依赖所选目标（吞吐/存储/KV/PPL）与权重，换目标可能改变",
            )


# ---------------------------------------------------------------- P4
def p4_e7() -> None:
    data = json.loads(
        (ROOT / "results/p4/e7/processed/summary.json").read_text(encoding="utf-8")
    )
    for scenario in (
        "cpu_np1_l4096",
        "cpu_np1_l512",
        "cpu_np1_l512_q8",
        "cpu_np4_l512",
        "cuda_np1_l4096",
        "cuda_np1_l512",
        "cuda_np1_l512_q8",
        "cuda_np4_l512",
    ):
        orig = data[f"{scenario}/orig"]
        opt = data[f"{scenario}/opt"]
        backend = "cpu" if scenario.startswith("cpu") else "cuda_ngl99"
        parts = scenario.split("_")
        parallel = int(next(p for p in parts if p.startswith("np"))[2:])
        length = int(next(p for p in parts if p.startswith("l"))[1:])
        kv = "q8_0/q8_0" if "q8" in scenario else "f16/f16"
        for impl, rec in (("orig", orig), ("opt", opt)):
            add(
                experiment_id=f"P4-E7-{scenario}-{impl}-TPUT",
                phase="P4",
                evidence_type="EXPLORATORY",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend=backend,
                source_commit=P2_COMMIT if impl == "orig" else P4_OPT_COMMIT,
                workload=f"l{length}_np{parallel}",
                threads=8,
                threads_batch=16,
                gpu_layers=0 if backend == "cpu" else 99,
                weight_quantization="Q4_K_M",
                kv_quantization=kv,
                context_length=16384,
                parallel_requests=parallel,
                metric="total_throughput",
                value=fmt(rec["total_throughput_tps_mean"]),
                unit="t/s",
                sample_count=rec["reps"],
                source_file=src("results/p4/e7/processed/summary.json"),
                analysis_method="mean_of_5_repetitions",
                limitations=LIM_P4,
            )
        add(
            experiment_id=f"P4-E7-{scenario}-RATIO",
            phase="P4",
            evidence_type="EXPLORATORY",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=backend,
            source_commit=P4_PAIR,
            workload=f"l{length}_np{parallel}",
            threads=8,
            threads_batch=16,
            gpu_layers=0 if backend == "cpu" else 99,
            weight_quantization="Q4_K_M",
            kv_quantization=kv,
            context_length=16384,
            parallel_requests=parallel,
            metric="throughput_ratio_opt_over_orig",
            value=fmt(opt["total_throughput_tps_mean"] / orig["total_throughput_tps_mean"]),
            unit="ratio",
            sample_count=orig["reps"],
            source_file=src("results/p4/e7/processed/summary.json"),
            analysis_method="ratio_of_means",
            limitations=LIM_P4,
        )

    for scenario in ("cpu_np4_l512", "cuda_np4_l512"):
        orig = data[f"{scenario}/orig"]
        opt = data[f"{scenario}/opt"]
        backend = "cpu" if scenario.startswith("cpu") else "cuda_ngl99"
        for metric, key, unit in (
            ("mean_tpot", "mean_tpot_ms_mean", "ms"),
            ("mean_e2e", "mean_e2e_ms_mean", "ms"),
        ):
            for impl, rec in (("orig", orig), ("opt", opt)):
                add(
                    experiment_id=f"P4-E7-{scenario}-{impl}-{metric.upper()}",
                    phase="P4",
                    evidence_type="EXPLORATORY",
                    model="Qwen3-1.7B",
                    model_revision=REV_P3P5["Qwen3-1.7B"],
                    backend=backend,
                    source_commit=P2_COMMIT if impl == "orig" else P4_OPT_COMMIT,
                    workload="l512_np4",
                    threads=8,
                    threads_batch=16,
                    gpu_layers=0 if backend == "cpu" else 99,
                    weight_quantization="Q4_K_M",
                    kv_quantization="f16/f16",
                    context_length=16384,
                    parallel_requests=4,
                    metric=metric,
                    value=fmt(rec[key]),
                    unit=unit,
                    sample_count=rec["reps"],
                    source_file=src("results/p4/e7/processed/summary.json"),
                    analysis_method="mean_of_5_repetitions",
                    limitations=LIM_P4,
                )


# ---------------------------------------------------------------- P5
def p5_main() -> None:
    rel = "results/p5/analysis/main_summary.csv"
    for r in read_csv(rel):
        backend, length, parallel = r["scenario_id"].split("_")
        length = int(length.replace("l", ""))
        parallel = int(parallel.replace("np", ""))
        workload = f"l{length}_np{parallel}"
        common = dict(
            phase="P5",
            evidence_type="FORMAL_PAIRED_EXPERIMENT",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=cuda_label(backend, "99"),
            workload=workload,
            threads=8,
            threads_batch=16,
            gpu_layers=0 if backend == "cpu" else 99,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=16384,
            parallel_requests=parallel,
            source_file=src(rel),
            limitations=LIM_P5_MAIN,
        )
        add(
            experiment_id=f"P5-MAIN-{r['scenario_id']}-ORIG-TPUT",
            source_commit=P2_COMMIT,
            metric="throughput",
            value=fmt(r["orig_median"]),
            unit="t/s",
            sample_count=r["n_pairs"],
            analysis_method="median_of_paired_windows",
            **common,
        )
        add(
            experiment_id=f"P5-MAIN-{r['scenario_id']}-OPT-TPUT",
            source_commit=P4_OPT_COMMIT,
            metric="throughput",
            value=fmt(r["opt_median"]),
            unit="t/s",
            sample_count=r["n_pairs"],
            analysis_method="median_of_paired_windows",
            **common,
        )
        add(
            experiment_id=f"P5-MAIN-{r['scenario_id']}-RATIO",
            source_commit=P5_PAIR,
            metric="throughput_ratio_opt_over_orig",
            value=fmt(r["ratio_median"]),
            unit="ratio",
            sample_count=r["n_pairs"],
            ci_lower=fmt(r["ci95_low"]),
            ci_upper=fmt(r["ci95_high"]),
            p_value=fmt(r["wilcoxon_p"]),
            analysis_method="paired_ratio_median_bootstrap_10000",
            **common,
        )
        for metric, column, unit in (
            ("tpot_reduction", "tpot_reduction_pct_median", "%"),
            ("e2e_reduction", "e2e_reduction_pct_median", "%"),
        ):
            add(
                experiment_id=f"P5-MAIN-{r['scenario_id']}-{metric.upper()}",
                source_commit=P5_PAIR,
                metric=metric,
                value=fmt(r[column]),
                unit=unit,
                sample_count=r["n_pairs"],
                analysis_method="paired_reduction_median",
                **common,
            )


ABLATION_CELL_THREADS = {
    "C1": ("8", "8"),
    "C2": ("8", "8"),
    "C3": ("8", "16"),
    "C4": ("8", "16"),
    "C5": ("16", "8"),
    "C6": ("16", "8"),
    "C7": ("16", "16"),
    "C8": ("16", "16"),
}


def p5_ablation() -> None:
    rel = "results/p7/reconciliation/p5_ablation_recomputed.csv"
    for r in read_csv(rel):
        test = r["test"]
        if test == "interaction_ratio":
            threads, tb = NA, NA
        else:
            numerator = r["numerator"].split(":")[0]
            denominator = r["denominator"].split(":")[0]
            threads = ABLATION_CELL_THREADS[numerator][0]
            tb_vals = {ABLATION_CELL_THREADS[numerator][1], ABLATION_CELL_THREADS[denominator][1]}
            tb = "/".join(sorted(tb_vals))
        add(
            experiment_id=f"P5-ABL-np{r['parallel']}-{test}",
            phase="P5",
            evidence_type="ABLATION",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend="cpu",
            source_commit=P5_PAIR,
            workload=f"l512_np{r['parallel']}",
            threads=threads,
            threads_batch=tb,
            gpu_layers=0,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=16384,
            parallel_requests=r["parallel"],
            metric="ratio",
            value=fmt(r["median"]),
            unit="ratio",
            sample_count=r["n"],
            ci_lower=fmt(r["ci_low"]),
            ci_upper=fmt(r["ci_high"]),
            p_value=NA,
            source_file=src(rel),
            analysis_method="paired_ratio_median_bootstrap_10000_offline_recompute",
            limitations=LIM_P5_ABL,
        )


def p5_generalization() -> None:
    rel = "results/p5/analysis/generalization_summary.csv"
    for r in read_csv(rel):
        model = model_label("qwen3-0.6b" if "0.6b" in r["condition_id"] else "qwen3-1.7b")
        backend_name = "cpu" if "_cpu_" in r["condition_id"] else "cuda"
        add(
            experiment_id=f"P5-GEN-{r['condition_id']}",
            phase="P5",
            evidence_type="EXPLORATORY",
            model=model,
            model_revision=REV_P3P5[model],
            backend=cuda_label(backend_name, r["ngl"]),
            source_commit=P5_PAIR,
            workload=f"l{r['input_length']}_np{r['parallel']}",
            threads=8,
            threads_batch=16,
            gpu_layers=r["ngl"],
            weight_quantization=r["quantization"],
            kv_quantization=r["kv"],
            context_length=16384,
            parallel_requests=r["parallel"],
            metric="throughput_ratio_opt_over_orig",
            value=fmt(r["ratio_median"]),
            unit="ratio",
            sample_count=r["n_pairs"],
            ci_lower=fmt(r["ci95_low"]),
            ci_upper=fmt(r["ci95_high"]),
            p_value=fmt(r["wilcoxon_p"]),
            source_file=src(rel),
            analysis_method="paired_ratio_median_bootstrap_10000",
            limitations=LIM_P5_GEN + f"；分组={r['group']}",
        )


def p5_quality() -> None:
    rel = "results/p5/analysis/quality_summary.csv"
    for r in read_csv(rel):
        if r["experiment"] == "E1":
            add(
                experiment_id=f"P5-QUAL-E1-{r['item']}",
                phase="P5",
                evidence_type="CORRECTNESS_TEST",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend="cpu",
                source_commit=P5_PAIR,
                workload=r["item"],
                threads=8,
                threads_batch=16,
                gpu_layers=0,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=NA,
                parallel_requests=1,
                metric="orig_vs_opt_exact_match",
                value="1" if r["orig_vs_opt_equal"] == "True" else "0",
                unit="boolean",
                sample_count=1,
                source_file=src(rel),
                analysis_method="byte_level_output_comparison",
                limitations=LIM_P5_QUAL,
            )
        elif r["experiment"] == "E2":
            add(
                experiment_id=f"P5-QUAL-E2-{r['item']}",
                phase="P5",
                evidence_type="CORRECTNESS_TEST",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend="cpu",
                source_commit=P5_PAIR,
                workload=f"logprob_{r['item']}",
                threads=8,
                threads_batch=16,
                gpu_layers=0,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=NA,
                parallel_requests=1,
                metric="orig_vs_opt_toplogprob_match",
                value="1",
                unit="fraction",
                sample_count=5,
                source_file=src(rel),
                analysis_method="logprob_vector_comparison",
                limitations=LIM_P5_QUAL + "；原始实现自身重复采样不一致，本行只记录OPT与ORIG一致",
            )
        elif r["experiment"] == "E3":
            add(
                experiment_id=f"P5-QUAL-E3-{r['item']}",
                phase="P5",
                evidence_type="CORRECTNESS_TEST",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend="cpu",
                source_commit=P5_PAIR,
                workload=f"top1_{r['item']}",
                threads=8 if "t8" not in r["item"] else 8,
                threads_batch=16,
                gpu_layers=0,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=NA,
                parallel_requests=4 if "np4" in r["item"] else 1,
                metric="top1_agreement",
                value=fmt(r["top1_agreement"]),
                unit="fraction",
                sample_count=r["steps"],
                ci_lower=NA,
                ci_upper=NA,
                p_value=NA,
                source_file=src(rel),
                analysis_method="token_level_top1_comparison",
                limitations=LIM_P5_QUAL,
            )
        elif r["experiment"] == "E4":
            add(
                experiment_id=f"P5-QUAL-E4-{r['item']}",
                phase="P5",
                evidence_type="CORRECTNESS_TEST",
                model=model_label("qwen3-0.6b" if "0.6b" in r["item"] else "qwen3-1.7b"),
                model_revision=REV_P3P5[
                    model_label("qwen3-0.6b" if "0.6b" in r["item"] else "qwen3-1.7b")
                ],
                backend="cpu" if "cpu" in r["item"] else "cuda_ngl99",
                source_commit=P4_OPT_COMMIT if r["item"].endswith("opt") else P2_COMMIT,
                workload="ppl_c512",
                threads=8,
                threads_batch=16,
                gpu_layers=0 if "cpu" in r["item"] else 99,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=512,
                parallel_requests=1,
                metric="perplexity",
                value=fmt(r["ppl"]),
                unit="ppl",
                sample_count=1,
                source_file=src(rel),
                analysis_method="single_pass_wikitext2_ppl",
                limitations=LIM_P5_QUAL,
            )
        elif r["experiment"] == "E5":
            add(
                experiment_id=f"P5-QUAL-E5-{r['item']}",
                phase="P5",
                evidence_type="CORRECTNESS_TEST",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend="cpu",
                source_commit=P4_OPT_COMMIT if r["item"].endswith("opt") else P2_COMMIT,
                workload="ppl_kv_c2048",
                threads=8,
                threads_batch=16,
                gpu_layers=0,
                weight_quantization="Q4_K_M",
                kv_quantization=r["kv_logged"],
                context_length=2048,
                parallel_requests=1,
                metric="perplexity",
                value=fmt(r["ppl"]),
                unit="ppl",
                sample_count=1,
                source_file=src(rel),
                analysis_method="single_pass_wikitext2_ppl",
                limitations=LIM_P5_QUAL,
            )


def p5_stability() -> None:
    rel = "results/p5/analysis/stability_summary.csv"
    for r in read_csv(rel):
        backend = r["backend"]
        add(
            experiment_id=f"P5-STAB-{backend}-{r['implementation'].upper()}",
            phase="P5",
            evidence_type="EXPLORATORY",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=cuda_label("cpu" if backend == "cpu" else "cuda", "99"),
            source_commit=P4_OPT_COMMIT if r["implementation"] == "opt" else P2_COMMIT,
            workload="l512_np4",
            threads=8,
            threads_batch=16,
            gpu_layers=0 if backend == "cpu" else 99,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=16384,
            parallel_requests=4,
            metric="throughput",
            value=fmt(r["median_tps"]),
            unit="t/s",
            sample_count=r["rounds"],
            ci_lower=NA,
            ci_upper=NA,
            p_value=NA,
            source_file=src(rel),
            analysis_method="median_over_stability_rounds",
            limitations=LIM_P5_STAB,
        )


def p5_resource() -> None:
    rel = "results/p5/analysis/resource_summary.csv"
    for r in read_csv(rel):
        if r["scenario_id"] not in {"cpu_l512_np4", "cuda_l512_np4"}:
            continue
        backend = "cpu" if r["scenario_id"].startswith("cpu") else "cuda_ngl99"
        impl = r["implementation"]
        add(
            experiment_id=f"P5-RES-{r['scenario_id']}-{impl}-RSS",
            phase="P5",
            evidence_type="EXPLORATORY",
            model="Qwen3-1.7B",
            model_revision=REV_P3P5["Qwen3-1.7B"],
            backend=backend,
            source_commit=P4_OPT_COMMIT if impl == "opt" else P2_COMMIT,
            workload="l512_np4",
            threads=8,
            threads_batch=16,
            gpu_layers=0 if backend == "cpu" else 99,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=16384,
            parallel_requests=4,
            metric="peak_rss",
            value=fmt(r["peak_rss_mib_median"]),
            unit="MiB",
            sample_count=r["n_windows"],
            source_file=src(rel),
            analysis_method="median_of_window_peaks",
            limitations=LIM_P5_STAB,
        )
        if backend != "cpu":
            add(
                experiment_id=f"P5-RES-{r['scenario_id']}-{impl}-VRAM",
                phase="P5",
                evidence_type="EXPLORATORY",
                model="Qwen3-1.7B",
                model_revision=REV_P3P5["Qwen3-1.7B"],
                backend=backend,
                source_commit=P4_OPT_COMMIT if impl == "opt" else P2_COMMIT,
                workload="l512_np4",
                threads=8,
                threads_batch=16,
                gpu_layers=99,
                weight_quantization="Q4_K_M",
                kv_quantization="f16/f16",
                context_length=16384,
                parallel_requests=4,
                metric="peak_vram",
                value=fmt(r["peak_vram_mib_median"]),
                unit="MiB",
                sample_count=r["n_windows"],
                source_file=src(rel),
                analysis_method="median_of_window_peaks",
                limitations=LIM_P5_STAB + "；GPU 计数为设备级，可能含其他进程",
            )


# ---------------------------------------------------------------- P6
def p6_reproduction() -> None:
    rel = "results/p6/reproduction/derived/p6_performance_summary.csv"
    for r in read_csv(rel):
        scenario = r["scenario_id"]
        pm = scenario.split("_")[0]
        parts = scenario.split("_")
        backend = parts[1]
        model = model_label(parts[2].replace("1.7b", "qwen3-1.7b"))
        length = int(parts[3].replace("l", ""))
        parallel = int(parts[4].replace("np", ""))
        backend_label = "cpu" if backend == "cpu" else "cuda_ngl99"
        common = dict(
            phase="P6",
            evidence_type="INDEPENDENT_REPRODUCTION",
            model=model,
            model_revision=REV_P1P2[model],
            backend=backend_label,
            workload=f"l{length}_np{parallel}",
            threads=8,
            threads_batch=16,
            gpu_layers=0 if backend == "cpu" else 99,
            weight_quantization="Q4_K_M",
            kv_quantization="f16/f16",
            context_length=16384,
            parallel_requests=parallel,
            source_file=src(rel),
            limitations=LIM_P6,
        )
        add(
            experiment_id=f"P6-{scenario}-ORIG-TPUT",
            source_commit=P6_COMMITS[pm].split(" (ORIG); ")[0],
            metric="throughput",
            value=fmt(r["orig_median"]),
            unit="t/s",
            sample_count=r["n_pairs"],
            analysis_method="median_of_paired_windows",
            **common,
        )
        add(
            experiment_id=f"P6-{scenario}-OPT-TPUT",
            source_commit=P6_COMMITS[pm].split("; ")[1].replace(" (OPT)", ""),
            metric="throughput",
            value=fmt(r["opt_median"]),
            unit="t/s",
            sample_count=r["n_pairs"],
            analysis_method="median_of_paired_windows",
            **common,
        )
        add(
            experiment_id=f"P6-{scenario}-RATIO",
            source_commit=P6_COMMITS[pm],
            metric="throughput_ratio_opt_over_orig",
            value=fmt(r["ratio_median"]),
            unit="ratio",
            sample_count=r["n_pairs"],
            ci_lower=fmt(r["ci95_low"]),
            ci_upper=fmt(r["ci95_high"]),
            p_value=fmt(r["wilcoxon_p"]),
            analysis_method="paired_ratio_median_bootstrap_10000",
            **common,
        )


def main() -> None:
    p1_environment()
    p2_reference()
    p2_thread_scaling()
    p2_core_types()
    p2_offload()
    p2_context()
    p2_microbench()
    p2_theory()
    p3_storage()
    p3_weight_performance()
    p3_ppl()
    p3_kv_capacity()
    p3_kv_performance()
    p3_joint()
    p3_recommendations()
    p4_e7()
    p5_main()
    p5_ablation()
    p5_generalization()
    p5_quality()
    p5_stability()
    p5_resource()
    p6_reproduction()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    by_phase: dict[str, int] = {}
    for row in rows:
        by_phase[row["phase"]] = by_phase.get(row["phase"], 0) + 1
    print(f"rows={len(rows)}")
    print("by_phase=" + json.dumps(by_phase, sort_keys=True))
    print(f"out={OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
