"""P2-H: cross-stage analysis and theory-vs-measurement comparison.

Every number is read from real result CSVs; nothing is typed in by hand.
Comparisons validate model/backend/test-type/context keys before dividing.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

from performance_model import (estimate_decode_flops, estimate_kv_cache_bytes,
                              estimate_prefill_flops, model_params,
                              offload_weight_fraction, tensor_weight_bytes)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS = PROJECT_ROOT / "results/p2"
OUT = RESULTS / "analysis"
HARDWARE = PROJECT_ROOT / "configs/p2/hardware_model.json"


def utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def num(value):
    if value in (None, "", "None"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if not rows:
        return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class Data:
    def __init__(self):
        self.reference = load_csv(RESULTS / "reference/repeat1/reference_results.csv")
        if not self.reference:
            self.reference = load_csv(RESULTS / "reference/reference_results.csv")
        self.repeatability = load_csv(RESULTS / "reference/repeatability_summary.csv")
        self.cpu = load_csv(RESULTS / "cpu/thread_scaling.csv")
        self.affinity = load_csv(RESULTS / "cpu/core_type_comparison.csv")
        self.offload = load_csv(RESULTS / "offload/offload_results.csv")
        self.evidence = load_csv(RESULTS / "offload/offload_evidence.csv")
        self.prefill = load_csv(RESULTS / "context/prefill_length_results.csv")
        self.depth = load_csv(RESULTS / "context/decode_depth_results.csv")
        self.generation = load_csv(RESULTS / "context/generation_length_results.csv")
        self.aux = load_csv(RESULTS / "context/aux_06b_results.csv")
        self.kv = load_csv(RESULTS / "context/kv_cache_results.csv")
        self.cpu_mb = load_csv(RESULTS / "microbench/cpu_memory_bandwidth.csv")
        self.gpu_mb = load_csv(RESULTS / "microbench/gpu_memory_bandwidth.csv")
        self.pcie = load_csv(RESULTS / "microbench/pcie_bandwidth.csv")
        self.resource = load_csv(RESULTS / "resource/resource_summary.csv")
        self.overhead = load_csv(RESULTS / "resource/monitor_overhead.csv")
        self.hardware = json.loads(HARDWARE.read_text(encoding="utf-8"))
        summaries = json.loads((RESULTS / "model/model_summary.json").read_text(
            encoding="utf-8"))
        self.models = {m["model_id"]: m for m in summaries}
        inventory = {}
        for row in load_csv(RESULTS / "model/tensor_inventory.csv"):
            inventory.setdefault(row["model_id"], []).append(row)
        self.inventory = inventory


def find(rows: list[dict], **conditions) -> dict | None:
    for row in rows:
        if all(str(row.get(k)) == str(v) for k, v in conditions.items()):
            return row
    return None


def validate_pair(a: dict, b: dict, fields=("model_id", "test_type", "n_threads",
                                            "n_prompt", "n_gen", "n_depth")) -> None:
    for field in fields:
        if str(a.get(field)) != str(b.get(field)):
            raise ValueError(f"non-comparable rows: {field} {a.get(field)} != {b.get(field)}")
    if str(a.get("no_op_offload")) != str(b.get("no_op_offload")):
        raise ValueError("non-comparable rows: no_op_offload differs")


def ratio(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def measured_bandwidth_gbps(hardware: dict, device: str) -> float | None:
    bytes_s = hardware.get(device, {}).get("measured_memory_bandwidth_bytes_s")
    return bytes_s / 1e9 if bytes_s else None


def bytes_per_token(data: Data, model_id: str, context: int) -> dict:
    meta = data.models[model_id]
    params = model_params(meta)
    weights = tensor_weight_bytes(data.inventory[model_id])
    kv = estimate_kv_cache_bytes(params, context)
    return {"weights": weights, "kv": kv, "total": weights + kv}


def ref_row(data: Data, model_id: str, backend: str, ngl: int, test_type: str) -> dict | None:
    return find(data.reference, model_id=model_id, backend=backend,
                requested_n_gpu_layers=ngl, test_type=test_type)


def calculate_reference_speedup(data: Data, comparison: list[dict]) -> None:
    for model_id, short in (("qwen3-1.7b", "17b"), ("qwen3-0.6b", "06b")):
        for test_type in ("pp", "tg"):
            cpu = ref_row(data, model_id, "cpu", 0, test_type)
            gpu0 = ref_row(data, model_id, "cuda", 0, test_type)
            gpu99 = ref_row(data, model_id, "cuda", 99, test_type)
            if cpu and gpu0:
                validate_pair(cpu, gpu0)
                value = ratio(num(gpu0["avg_ts"]), num(cpu["avg_ts"]))
                comparison.append({
                    "category": "reference", "model_id": model_id,
                    "condition_id": f"cuda_ngl0_vs_cpu_{short}_{test_type}",
                    "test_type": test_type,
                    "metric": "gpu_ngl0_speedup_vs_cpu", "value": round(value, 4),
                    "unit": "x", "source_file": "reference/repeat1/reference_results.csv",
                    "evidence_grade": "B",
                    "notes": f"CPU {cpu['avg_ts']} vs CUDA ngl0 {gpu0['avg_ts']} t/s"})
            if gpu0 and gpu99:
                validate_pair(gpu0, gpu99)
                value = ratio(num(gpu99["avg_ts"]), num(gpu0["avg_ts"]))
                comparison.append({
                    "category": "reference", "model_id": model_id,
                    "condition_id": f"cuda_ngl99_vs_ngl0_{short}_{test_type}",
                    "test_type": test_type,
                    "metric": "max_offload_speedup_vs_ngl0", "value": round(value, 4),
                    "unit": "x", "source_file": "reference/repeat1/reference_results.csv",
                    "evidence_grade": "B",
                    "notes": f"ngl0 {gpu0['avg_ts']} vs ngl99 {gpu99['avg_ts']} t/s"})


def analyze_cpu_scaling(data: Data, comparison: list[dict]) -> None:
    for row in data.cpu:
        if row["test_type"] not in ("pp", "tg"):
            continue
        comparison.append({
            "category": "cpu_scaling", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "cpu/thread_scaling.csv", "evidence_grade": "A",
            "notes": f"threads={row['threads']} speedup={row['speedup_vs_t1']} "
                     f"efficiency={row['parallel_efficiency']}"})
    for row in data.affinity:
        if row["test_type"] not in ("pp", "tg"):
            continue
        comparison.append({
            "category": "core_affinity", "model_id": "qwen3-1.7b",
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "cpu/core_type_comparison.csv", "evidence_grade": "A",
            "notes": f"{row['core_type']} mask={row['requested_affinity']} "
                     f"verified={row['effective_affinity_verified']} "
                     f"speedup_vs_P1={row.get('speedup_vs_dp1')}"})

    p1 = find(data.affinity, condition_id="d3_d_p1", test_type="tg")
    e1 = find(data.affinity, condition_id="d3_d_e1", test_type="tg")
    if p1 and e1:
        comparison.append({
            "category": "core_affinity", "model_id": "qwen3-1.7b",
            "condition_id": "P1_vs_E1_tg", "test_type": "tg",
            "metric": "p_core_vs_e_core_single_thread", "value":
                round(num(p1["avg_ts"]) / num(e1["avg_ts"]), 4), "unit": "x",
            "source_file": "cpu/core_type_comparison.csv", "evidence_grade": "B",
            "notes": f"P1 {p1['avg_ts']} vs E1 {e1['avg_ts']} t/s"})
    p6 = find(data.affinity, condition_id="d3_d_p6", test_type="tg")
    p12 = find(data.affinity, condition_id="d3_d_p12", test_type="tg")
    if p6 and p12:
        comparison.append({
            "category": "core_affinity", "model_id": "qwen3-1.7b",
            "condition_id": "P12_vs_P6_tg", "test_type": "tg",
            "metric": "smt_gain_at_fixed_6_cores", "value":
                round(num(p12["avg_ts"]) / num(p6["avg_ts"]), 4), "unit": "x",
            "source_file": "cpu/core_type_comparison.csv", "evidence_grade": "B",
            "notes": f"P12 {p12['avg_ts']} vs P6 {p6['avg_ts']} t/s"})


def analyze_offload_scaling(data: Data, comparison: list[dict]) -> None:
    for row in data.offload:
        comparison.append({
            "category": "offload", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "offload/offload_results.csv", "evidence_grade": "A",
            "notes": f"-ngl={row['requested_gpu_layers']} "
                     f"speedup_vs_ngl0={row['speedup_vs_ngl0']}"})
    for row in data.evidence:
        comparison.append({
            "category": "offload_evidence", "model_id": row["model_id"],
            "condition_id": f"evidence_ngl{row['requested_gpu_layers']}",
            "test_type": "buffer", "metric": "actual_gpu_weight_fraction",
            "value": num(row["actual_gpu_weight_storage_fraction"]), "unit": "fraction",
            "source_file": "offload/offload_evidence.csv", "evidence_grade": "A",
            "notes": f"theory={row['theory_gpu_weight_fraction']} "
                     f"requested={row['requested_gpu_layers']} "
                     f"actual_units={row['actual_offloaded_units']}"})


def analyze_context_scaling(data: Data, comparison: list[dict]) -> None:
    for row in data.prefill:
        comparison.append({
            "category": "prefill_length", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "pp",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/prefill_length_results.csv", "evidence_grade": "A",
            "notes": f"prompt={row['requested_context']} ngl={row['n_gpu_layers']}"})
    for row in data.depth:
        comparison.append({
            "category": "decode_depth", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/decode_depth_results.csv", "evidence_grade": "A",
            "notes": f"depth={int(row['requested_context']) - 128} "
                     f"ngl={row['n_gpu_layers']}"})
    for row in data.generation:
        comparison.append({
            "category": "generation_length", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/generation_length_results.csv",
            "evidence_grade": "A",
            "notes": f"gen={row['n_gen']} depth=512 ngl={row['n_gpu_layers']}"})
    for row in data.aux:
        comparison.append({
            "category": "aux_06b", "model_id": row["model_id"],
            "condition_id": row["condition_id"],
            "test_type": "pp" if num(row["n_prompt"]) else "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/aux_06b_results.csv", "evidence_grade": "A",
            "notes": f"prompt={row['n_prompt']} gen={row['n_gen']} "
                     f"depth={row['n_depth']} ngl={row['n_gpu_layers']}"})


def analyze_microbench(data: Data, comparison: list[dict]) -> None:
    triad = [r for r in data.cpu_mb if r["operation"] == "triad"]
    for threads in sorted({int(r["threads"]) for r in triad}):
        values = [num(r["effective_bandwidth_gbps"]) for r in triad
                  if int(r["threads"]) == threads]
        value = median(values)
        if value:
            comparison.append({
                "category": "microbench_cpu", "model_id": "",
                "condition_id": f"triad_t{threads}", "test_type": "bandwidth",
                "metric": "effective_bandwidth", "value": round(value, 3),
                "unit": "GB/s", "source_file": "microbench/cpu_memory_bandwidth.csv",
                "evidence_grade": "A", "notes": "triad, 128 MiB arrays, not official STREAM"})
    gpu = [r for r in data.gpu_mb if r["test"] == "d2d_triad"]
    for size in sorted({float(r["size_mib"]) for r in gpu}):
        value = median([num(r["gbps_event"]) for r in gpu
                        if float(r["size_mib"]) == size])
        if value:
            comparison.append({
                "category": "microbench_gpu", "model_id": "",
                "condition_id": f"d2d_triad_{int(size)}mib", "test_type": "bandwidth",
                "metric": "effective_bandwidth", "value": round(value, 3),
                "unit": "GB/s", "source_file": "microbench/gpu_memory_bandwidth.csv",
                "evidence_grade": "A", "notes": "CUDA event time; effective device copy"})
    for test in sorted({r["test"] for r in data.pcie}):
        value = median([num(r["gbps_wall"]) for r in data.pcie
                        if r["test"] == test and float(r["size_mib"]) == 256.0])
        if value:
            comparison.append({
                "category": "microbench_pcie", "model_id": "",
                "condition_id": f"{test}_256mib", "test_type": "transfer",
                "metric": "effective_bandwidth_wall", "value": round(value, 3),
                "unit": "GB/s", "source_file": "microbench/pcie_bandwidth.csv",
                "evidence_grade": "A", "notes": "host wall time incl. driver overhead"})
    for row in data.resource:
        comparison.append({
            "category": "resource", "model_id": "qwen3-1.7b",
            "condition_id": f"{row['condition_id']}_{row['workload']}",
            "test_type": row["workload"], "metric": "cpu_process_percent_median",
            "value": num(row["cpu_process_median"]), "unit": "%",
            "source_file": "resource/resource_summary.csv", "evidence_grade": "A",
            "notes": f"gpu_util_median={row['gpu_util_median']} "
                     f"gpu_mem_median={row['gpu_mem_median_mib']} "
                     f"throughput_median={row['avg_ts_median']}"})
    for row in data.kv:
        comparison.append({
            "category": "kv_cache", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "kv",
            "metric": "preallocated_kv_mib", "value": num(row["actual_allocated_kv_mib"]),
            "unit": "MiB", "source_file": "context/kv_cache_results.csv",
            "evidence_grade": "A",
            "notes": f"theoretical={row['theoretical_kv_mib']} "
                     f"capacity={row['configured_context_capacity']} "
                     f"type={row['kv_type_k']}/{row['kv_type_v']}"})


def compare_theory_and_measurement(data: Data) -> list[dict]:
    rows = []
    cpu_bw = measured_bandwidth_gbps(data.hardware, "cpu")
    gpu_bw = measured_bandwidth_gbps(data.hardware, "gpu")
    for model_id in ("qwen3-1.7b", "qwen3-0.6b"):
        params = model_params(data.models[model_id])
        for context in (512, 4096):
            byte_info = bytes_per_token(data, model_id, context)
            for mode, backend, ngl, device_bw in (
                    ("cpu", "cpu", 0, cpu_bw),
                    ("cuda_ngl99", "cuda", 99, gpu_bw)):
                for test_type in ("pp", "tg"):
                    if context == 512:
                        measured = ref_row(data, model_id, backend, ngl, test_type)
                        ts = num(measured["avg_ts"]) if measured else None
                    elif test_type == "tg":
                        depth_row = find(data.depth, model_id=model_id,
                                         n_gpu_layers=ngl,
                                         requested_context=context + 128)
                        ts = num(depth_row["avg_ts"]) if depth_row else None
                    else:
                        source = data.prefill if model_id == "qwen3-1.7b" else data.aux
                        pre = find(source, model_id=model_id, n_gpu_layers=ngl,
                                   requested_context=context, n_prompt=context)
                        ts = num(pre["avg_ts"]) if pre else None
                    if ts is None:
                        continue
                    eff_bw = byte_info["total"] * ts / 1e9
                    ceiling = (device_bw / (byte_info["total"] / 1e9)
                               if device_bw else None)
                    rows.append({
                        "model_id": model_id, "mode": mode, "workload": test_type,
                        "context": context,
                        "weights_bytes": byte_info["weights"],
                        "kv_bytes": byte_info["kv"],
                        "bytes_per_token_assumed": byte_info["total"],
                        "measured_ts": round(ts, 3),
                        "effective_bandwidth_gbps": round(eff_bw, 3),
                        "measured_hardware_bandwidth_gbps":
                            round(device_bw, 3) if device_bw else None,
                        "bandwidth_utilization": round(eff_bw / device_bw, 4)
                            if device_bw else None,
                        "memory_bound_ceiling_ts": round(ceiling, 3) if ceiling else None,
                        "evidence_grade": "B" if device_bw else "C",
                        "notes": "effective bandwidth is a model-based estimate, "
                                 "not a DRAM counter; bytes = weights(excl. token_embd) "
                                 "+ theoretical KV",
                        "workload_note": (
                            "prefill reuses the same weights for all prompt tokens, "
                            "so bytes_per_token does not bound PP; PP utilization "
                            "values above 100% mark a compute-bound workload"
                            if test_type == "pp" else
                            "decode reads weights and KV once per generated token; "
                            "utilization > 100% means the microbench is a lower "
                            "bound for this read-dominated access pattern"),
                    })
    return rows


def analyze_context_kv(data: Data) -> list[dict]:
    rows = []
    for model_id in ("qwen3-1.7b", "qwen3-0.6b"):
        for ngl in (0, 8, 99):
            shallow = find(data.depth, model_id=model_id, n_gpu_layers=ngl,
                           requested_context=256)
            deep = find(data.depth, model_id=model_id, n_gpu_layers=ngl,
                        requested_context=4224)
            if shallow and deep:
                rows.append({
                    "model_id": model_id, "n_gpu_layers": ngl,
                    "depth128_ts": num(shallow["avg_ts"]),
                    "depth4096_ts": num(deep["avg_ts"]),
                    "retention_ratio": round(num(deep["avg_ts"]) / num(shallow["avg_ts"]), 4),
                    "evidence_grade": "A",
                    "notes": "TG with 128 generated tokens from depth 128 vs 4096",
                })
    return rows


def bottleneck_analysis(data: Data, theory_rows: list[dict],
                        kv_retention: list[dict]) -> list[dict]:
    cpu_bw = measured_bandwidth_gbps(data.hardware, "cpu")
    gpu_bw = measured_bandwidth_gbps(data.hardware, "gpu")
    rows = []

    cpu_tg = next((r for r in theory_rows if r["model_id"] == "qwen3-1.7b"
                   and r["mode"] == "cpu" and r["workload"] == "tg"
                   and r["context"] == 512), None)
    if cpu_tg and cpu_bw:
        rows.append({
            "candidate": "CPU decode memory bandwidth",
            "key_metric": "effective vs microbench bandwidth",
            "key_value": f"{cpu_tg['effective_bandwidth_gbps']} / {cpu_bw:.1f} GB/s "
                         f"({cpu_tg['bandwidth_utilization']:.0%}); triad is an "
                         f"adaptive multi-stream bound, not a read-only ceiling",
            "evidence": "P2-C/P2-F decode throughput and P2-G triad microbench",
            "theory_basis": "decode reads weights + KV every token; bandwidth-bound ceiling",
            "evidence_strength": "direct throughput + direct microbench (indirect attribution)",
            "next_validation": "P3 quantized-weight comparison; CPU DRAM counters if available",
        })
    gpu_tg = next((r for r in theory_rows if r["model_id"] == "qwen3-1.7b"
                   and r["mode"] == "cuda_ngl99" and r["workload"] == "tg"
                   and r["context"] == 512), None)
    if gpu_tg and gpu_bw:
        rows.append({
            "candidate": "GPU decode memory bandwidth",
            "key_metric": "effective vs device copy bandwidth",
            "key_value": f"{gpu_tg['effective_bandwidth_gbps']} / {gpu_bw:.1f} GB/s "
                         f"({gpu_tg['bandwidth_utilization']:.0%}); the d2d microbench "
                         f"ran on a shared GPU and is a lower bound",
            "evidence": "P2-C/CUDA decode and P2-G device-copy microbench",
            "theory_basis": "decode reads quantized weights + KV each step",
            "evidence_strength": "direct throughput + direct microbench (indirect attribution)",
            "next_validation": "P3 quantization; Nsight Compute DRAM counters if permitted",
        })

    tg = {r["condition_id"]: num(r["avg_ts"]) for r in data.cpu
          if r["model_id"] == "qwen3-1.7b" and r["test_type"] == "tg"}
    if tg.get("d1_17b_t6") and tg.get("d1_17b_t12"):
        rows.append({
            "candidate": "CPU thread scheduling / SMT",
            "key_metric": "TG t/s at 6 / 8 / 12 / 16 threads",
            "key_value": f"{tg.get('d1_17b_t6'):.2f} / {tg.get('d1_17b_t8'):.2f} / "
                         f"{tg.get('d1_17b_t12'):.2f} / {tg.get('d1_17b_t16'):.2f}",
            "evidence": "P2-D thread-scaling and affinity cases (P vs E, SMT)",
            "theory_basis": "decode is latency-sensitive; sync overhead and SMT sharing",
            "evidence_strength": "direct measurement",
            "next_validation": "P4 scheduler/affinity variants with same protocol",
        })
    p1 = find(data.affinity, condition_id="d3_d_p1", test_type="tg")
    e1 = find(data.affinity, condition_id="d3_d_e1", test_type="tg")
    if p1 and e1:
        rows.append({
            "candidate": "CPU P-core / E-core heterogeneity",
            "key_metric": "single-thread P1 vs E1 TG",
            "key_value": f"{num(p1['avg_ts']):.2f} vs {num(e1['avg_ts']):.2f} t/s "
                         f"({num(p1['avg_ts']) / num(e1['avg_ts']):.2f}x)",
            "evidence": "P2-D verified per-thread affinity masks",
            "theory_basis": "E-cores have lower IPC/clocks; workload placement matters",
            "evidence_strength": "direct measurement",
            "next_validation": "P4 hybrid scheduling experiments",
        })

    if data.offload:
        pp0 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=0,
                   test_type="pp")
        pp8 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=8,
                   test_type="pp")
        pp99 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=99,
                    test_type="pp")
        pcie_h2d = median([num(r["gbps_wall"]) for r in data.pcie
                           if r["test"] == "h2d_pinned"
                           and float(r["size_mib"]) == 256.0])
        rows.append({
            "candidate": "CPU-GPU transfer in partial offload",
            "key_metric": "PP t/s ngl0 / ngl8 / ngl99",
            "key_value": f"{num(pp0['avg_ts']):.2f} / {num(pp8['avg_ts']):.2f} / "
                         f"{num(pp99['avg_ts']):.2f}; pinned H2D "
                         f"{pcie_h2d:.1f} GB/s" if pcie_h2d else "partial offload data",
            "evidence": "P2-E offload sweep + P2-G PCIe microbench",
            "theory_basis": "partial offload keeps activations crossing the link; "
                            "volume is not traced",
            "evidence_strength": "indirect evidence (timing + microbench only)",
            "next_validation": "P4 scheduler with transfer counters/tracing",
        })

    if not any(r.get("test") == "d2d_triad" for r in data.gpu_mb):
        strength = "cannot confirm"
    else:
        strength = "cannot confirm (no kernel-level profiler data)"
    rows.append({
        "candidate": "Kernel launch overhead",
        "key_metric": "launch count / gaps",
        "key_value": "no profiler data",
        "evidence": "Nsight Systems/Compute not present in these runs",
        "theory_basis": "small batch decode launches many short kernels",
        "evidence_strength": strength,
        "next_validation": "P4 with Nsight Systems if installed",
    })

    if kv_retention:
        first = kv_retention[0]
        kv4096 = next((r for r in data.kv if r["model_id"] == "qwen3-1.7b"
                       and r["configured_context_capacity"] == 4096), None)
        rows.append({
            "candidate": "KV cache growth with context",
            "key_metric": "TG retention depth4096 vs depth128",
            "key_value": f"{first['retention_ratio']:.3f} (ngl={first['n_gpu_layers']}); "
                         f"preallocated KV={kv4096['actual_allocated_kv_mib']} MiB"
                         if kv4096 else f"{first['retention_ratio']:.3f}",
            "evidence": "P2-F depth sweep and KV buffer logs",
            "theory_basis": "attention reads KV proportional to depth; KV capacity is "
                            "preallocated",
            "evidence_strength": "direct measurement (throughput and buffers)",
            "next_validation": "P3 KV quantization / P4 attention kernels",
        })
    return rows


def optimization_candidates(data: Data, theory_rows: list[dict]) -> list[dict]:
    cpu_tg = next((r for r in theory_rows if r["model_id"] == "qwen3-1.7b"
                   and r["mode"] == "cpu" and r["workload"] == "tg"
                   and r["context"] == 512), None)
    gpu_tg = next((r for r in theory_rows if r["model_id"] == "qwen3-1.7b"
                   and r["mode"] == "cuda_ngl99" and r["workload"] == "tg"
                   and r["context"] == 512), None)
    rows = [
        {
            "candidate": "Quantization and weight storage",
            "objective": "reduce decode weight bytes and raise tokens/s",
            "evidence": (f"CPU decode effective bandwidth "
                         f"{cpu_tg['effective_bandwidth_gbps']} GB/s at Q4_K_M; "
                         f"GPU {gpu_tg['effective_bandwidth_gbps']} GB/s"
                         if cpu_tg and gpu_tg else "decode bandwidth estimate"),
            "source_locations": "src/llama-quant.cpp; ggml/src/ggml-cpu/quants.c; "
                                "ggml/src/ggml-cuda/dequantize.cuh; ggml/src/ggml-cuda/mmq*",
            "implementation": "P3: compare Q4_K_M vs lower-bit formats, measure PP/TG "
                              "and perplexity; no changes in P2",
            "expected_metric": "tokens/s, model size, quality delta",
            "risk": "accuracy loss; kernel support and dequant overhead",
            "validation": "same llama-bench protocol, -nopo 1, multi-pass medians",
        },
        {
            "candidate": "CPU hybrid-core scheduling",
            "objective": "choose thread count/affinity per phase (PP vs TG)",
            "evidence": "P2-D thread curves and verified P/E/SMT affinity cases",
            "source_locations": "ggml/src/ggml-cpu/ggml-cpu.c; "
                                "ggml/src/ggml-cpu/ggml-cpu.cpp",
            "implementation": "P4: stage-aware thread counts and affinity policies",
            "expected_metric": "TG tokens/s at fixed power; PP unchanged",
            "risk": "oversubscription, external workload interference",
            "validation": "P2-D style masks + multi-pass medians",
        },
        {
            "candidate": "CPU-GPU scheduling and offload",
            "objective": "reduce partial-offload stalls and transfer volume",
            "evidence": "P2-E offload curve, P2-G PCIe bandwidth, no traced transfer bytes",
            "source_locations": "ggml/src/ggml-backend.cpp; src/llama-model.cpp:1923-1948",
            "implementation": "P4: tensor placement / overlap experiments",
            "expected_metric": "PP/TG at ngl 4-24; GPU utilization",
            "risk": "host synchronization, scheduling overhead",
            "validation": "add transfer tracing before claiming PCIe causality",
        },
        {
            "candidate": "KV cache dtype and attention",
            "objective": "reduce KV bytes and decode attention cost at long depth",
            "evidence": "P2-F depth retention and KV theory vs preallocated buffers",
            "source_locations": "src/llama-kv-cache.cpp; ggml/src/ggml-cuda/fattn.cu",
            "implementation": "P3/P4: quantized KV types, flash-attention variants",
            "expected_metric": "tokens/s at depth 2048-4096; KV MiB",
            "risk": "accuracy and kernel support",
            "validation": "P2-F depth protocol with type_k/type_v overrides",
        },
        {
            "candidate": "Batch and kernel execution",
            "objective": "improve small-matrix GPU efficiency",
            "evidence": "P2-G resource timelines; no kernel-level counters",
            "source_locations": "ggml/src/ggml-cuda/*.cu; tools/llama-bench/llama-bench.cpp",
            "implementation": "later: batch/ubatch and launch batching experiments",
            "expected_metric": "GPU decode tokens/s and launch gaps",
            "risk": "unverified without profiler",
            "validation": "Nsight Systems availability check first",
        },
    ]
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(PROJECT_ROOT))
    args = parser.parse_args(argv)
    data = Data()
    OUT.mkdir(parents=True, exist_ok=True)

    comparison: list[dict] = []
    calculate_reference_speedup(data, comparison)
    analyze_cpu_scaling(data, comparison)
    analyze_offload_scaling(data, comparison)
    analyze_context_scaling(data, comparison)
    analyze_microbench(data, comparison)
    theory_rows = compare_theory_and_measurement(data)
    kv_retention = analyze_context_kv(data)
    bottlenecks = bottleneck_analysis(data, theory_rows, kv_retention)
    candidates = optimization_candidates(data, theory_rows)

    write_csv(OUT / "performance_comparison.csv", comparison)
    write_csv(OUT / "theory_vs_measurement.csv", theory_rows)
    write_csv(OUT / "bottleneck_analysis.csv", bottlenecks)
    write_csv(OUT / "optimization_candidates.csv", candidates)
    write_csv(OUT / "context_kv_summary.csv", kv_retention)
    manifest = {
        "generated_utc": utc_now(),
        "sources_present": {
            "reference": len(data.reference), "cpu": len(data.cpu),
            "affinity": len(data.affinity), "offload": len(data.offload),
            "prefill": len(data.prefill), "depth": len(data.depth),
            "generation": len(data.generation), "kv": len(data.kv),
            "cpu_microbench": len(data.cpu_mb), "gpu_microbench": len(data.gpu_mb),
            "pcie": len(data.pcie), "resource": len(data.resource),
        },
        "theory_rows": len(theory_rows), "bottlenecks": len(bottlenecks),
        "candidates": len(candidates),
    }
    (OUT / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
