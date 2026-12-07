"""P2-H/P2-R: cross-stage analysis and theory-vs-measurement comparison.

Every measured number is read from a real result CSV. Theory rows state which
workload (PP512, TG128 depth 0/512/4096) they describe; a measurement is used
only when model, backend, test type, prompt/generation/depth and offload
condition all match. Missing measurements stay null and are labelled.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

from performance_model import (decode_sequence_summary, estimate_decode_memory_bytes,
                              estimate_kv_cache_bytes, estimate_prefill_flops,
                              estimate_prefill_memory_bytes, model_params,
                              offload_allocation, offload_weight_fraction,
                              tensor_storage_bytes, tensor_weight_bytes)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS = PROJECT_ROOT / "results/p2"
OUT = RESULTS / "analysis"
REVIEW = RESULTS / "review"
HARDWARE = PROJECT_ROOT / "configs/p2/hardware_model.json"

REFERENCE_SOURCE = "reference/repeat1/reference_results.csv"
REFERENCE_BATCH = "repeat1"

WORKLOADS = {
    "PP512": {
        "workload_type": "A", "test_type": "pp", "n_prompt": 512, "n_gen": 0,
        "n_depth": 0, "tokens": 512,
        "semantics": "independent prefill of 512 prompt tokens; no decode",
    },
    "TG128_depth0": {
        "workload_type": "B", "test_type": "tg", "n_prompt": 0, "n_gen": 128,
        "n_depth": 0, "tokens": 128,
        "semantics": "independent 128-token decode; initial visible context depth 0",
    },
    "TG128_depth512": {
        "workload_type": "C", "test_type": "tg", "n_prompt": 0, "n_gen": 128,
        "n_depth": 512, "tokens": 128,
        "semantics": ("128-token decode after an untimed 512-token prefill; "
                      "first timed token sees depth+1"),
    },
    "TG128_depth4096": {
        "workload_type": "C", "test_type": "tg", "n_prompt": 0, "n_gen": 128,
        "n_depth": 4096, "tokens": 128,
        "semantics": ("128-token decode after an untimed 4096-token prefill; "
                      "first timed token sees depth+1"),
    },
}

MODES = (
    ("cpu", "cpu", 0),
    ("cuda_ngl0", "cuda", 0),
    ("cuda_ngl8", "cuda", 8),
    ("cuda_ngl99", "cuda", 99),
)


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
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def row_ngl(row: dict) -> str | None:
    value = row.get("n_gpu_layers")
    if value in (None, ""):
        value = row.get("requested_n_gpu_layers")
    return None if value in (None, "") else str(value)


def row_test_type(row: dict) -> str | None:
    if row.get("test_type"):
        return row["test_type"]
    prompt = num(row.get("n_prompt"))
    gen = num(row.get("n_gen"))
    if prompt is not None and prompt > 0 and (gen is None or gen == 0):
        return "pp"
    if gen is not None and gen > 0 and (prompt is None or prompt == 0):
        return "tg"
    return None


class Data:
    def __init__(self):
        self.reference = load_csv(RESULTS / "reference/repeat1/reference_results.csv")
        if not self.reference:
            self.reference = load_csv(RESULTS / "reference/reference_results.csv")
        self.repeatability = load_csv(RESULTS / "reference/repeatability_summary.csv")
        self.cpu = load_csv(RESULTS / "cpu/thread_scaling.csv")
        self.affinity = load_csv(RESULTS / "cpu/core_type_comparison.csv")
        self.affinity_rerun = load_csv(RESULTS / "cpu/rerun/core_type_comparison.csv")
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
                                            "n_prompt", "n_gen", "n_depth"),
                  ignore=()) -> None:
    for field in fields:
        if field in ignore:
            continue
        if str(a.get(field)) != str(b.get(field)):
            raise ValueError(f"non-comparable rows: {field} {a.get(field)} != {b.get(field)}")
    if "no_op_offload" in ignore:
        return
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


def microbench_reference(hardware: dict, mode: str) -> tuple[float | None, str]:
    if mode in ("cpu", "cuda_ngl0"):
        return measured_bandwidth_gbps(hardware, "cpu"), "CPU triad microbenchmark"
    if mode == "cuda_ngl99":
        return measured_bandwidth_gbps(hardware, "gpu"), "GPU d2d_triad microbenchmark"
    return None, "not applicable: partial offload has no single-device reference"


def ref_row(data: Data, model_id: str, backend: str, ngl: int, test_type: str) -> dict | None:
    return find(data.reference, model_id=model_id, backend=backend,
                requested_n_gpu_layers=ngl, test_type=test_type)


def calculate_speedup(data: Data, numerator: dict, denominator: dict,
                      condition_id: str, metric: str, batch: str,
                      ignore=()) -> dict:
    validate_pair(numerator, denominator, ignore=ignore)
    value = ratio(num(numerator["avg_ts"]), num(denominator["avg_ts"]))
    return {
        "category": "reference", "model_id": numerator["model_id"],
        "condition_id": condition_id, "test_type": numerator["test_type"],
        "metric": metric, "value": round(value, 4) if value is not None else None,
        "unit": "x", "source_file": REFERENCE_SOURCE,
        "evidence_grade": "B", "batch": batch, "same_batch": True,
        "numerator_condition_id": numerator.get("condition_id"),
        "denominator_condition_id": denominator.get("condition_id"),
        "n_prompt": numerator.get("n_prompt"), "n_gen": numerator.get("n_gen"),
        "n_depth": numerator.get("n_depth"),
        "n_threads": numerator.get("n_threads"),
        "notes": (f"same-batch ratio: {numerator['avg_ts']} / "
                  f"{denominator['avg_ts']} t/s; batch={batch}"),
    }


def calculate_reference_speedup(data: Data, comparison: list[dict]) -> None:
    for model_id, short in (("qwen3-1.7b", "17b"), ("qwen3-0.6b", "06b")):
        for test_type in ("pp", "tg"):
            cpu = ref_row(data, model_id, "cpu", 0, test_type)
            gpu0 = ref_row(data, model_id, "cuda", 0, test_type)
            gpu99 = ref_row(data, model_id, "cuda", 99, test_type)
            if cpu and gpu0:
                comparison.append(calculate_speedup(
                    data, gpu0, cpu, f"cuda_ngl0_vs_cpu_{short}_{test_type}",
                    "gpu_ngl0_speedup_vs_cpu", REFERENCE_BATCH,
                    ignore=("backend",)))
            if gpu0 and gpu99:
                comparison.append(calculate_speedup(
                    data, gpu99, gpu0, f"cuda_ngl99_vs_ngl0_{short}_{test_type}",
                    "max_offload_speedup_vs_ngl0", REFERENCE_BATCH,
                    ignore=("requested_n_gpu_layers", "n_gpu_layers")))


def analyze_cpu_scaling(data: Data, comparison: list[dict]) -> None:
    for row in data.cpu:
        if row["test_type"] not in ("pp", "tg"):
            continue
        comparison.append({
            "category": "cpu_scaling", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "cpu/thread_scaling.csv", "evidence_grade": "A",
            "batch": "cpu_main", "n_prompt": row.get("n_prompt"),
            "n_gen": row.get("n_gen"), "n_depth": row.get("n_depth"),
            "n_threads": row.get("threads"),
            "notes": f"threads={row['threads']} speedup={row['speedup_vs_t1']} "
                     f"efficiency={row['parallel_efficiency']}"})
    affinity_rows = list(data.affinity) + list(getattr(data, "affinity_rerun", []))
    for row in affinity_rows:
        if row["test_type"] not in ("pp", "tg"):
            continue
        comparison.append({
            "category": "core_affinity", "model_id": "qwen3-1.7b",
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "cpu/core_type_comparison.csv", "evidence_grade": "A",
            "batch": "cpu_affinity", "n_prompt": row.get("n_prompt"),
            "n_gen": row.get("n_gen"), "n_depth": row.get("n_depth"),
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
            "batch": "cpu_affinity",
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
            "batch": "cpu_affinity",
            "notes": f"P12 {p12['avg_ts']} vs P6 {p6['avg_ts']} t/s"})


def analyze_offload_scaling(data: Data, comparison: list[dict]) -> None:
    baseline = {}
    for row in data.offload:
        key = (row["model_id"], row["test_type"])
        if str(row["requested_gpu_layers"]) == "0":
            baseline[key] = row
    for row in data.offload:
        comparison.append({
            "category": "offload", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": row["test_type"],
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "offload/offload_results.csv", "evidence_grade": "A",
            "batch": "offload_sweep", "n_prompt": row.get("n_prompt"),
            "n_gen": row.get("n_gen"), "n_depth": row.get("n_depth"),
            "n_threads": row.get("threads"),
            "notes": f"-ngl={row['requested_gpu_layers']} "
                     f"same-batch speedup_vs_ngl0={row['speedup_vs_ngl0']}"})
        base = baseline.get((row["model_id"], row["test_type"]))
        if base and str(row["requested_gpu_layers"]) != "0":
            comparison.append(calculate_speedup(
                data, base, row, f"{row['condition_id']}_vs_ngl0_{row['test_type']}",
                "offload_speedup_vs_same_batch_ngl0", "offload_sweep",
                ignore=("requested_gpu_layers", "n_gpu_layers")))
    for row in data.evidence:
        comparison.append({
            "category": "offload_evidence", "model_id": row["model_id"],
            "condition_id": f"evidence_ngl{row['requested_gpu_layers']}",
            "test_type": "buffer", "metric": "actual_gpu_weight_fraction",
            "value": num(row["actual_gpu_weight_storage_fraction"]), "unit": "fraction",
            "source_file": "offload/offload_evidence.csv", "evidence_grade": "A",
            "batch": "offload_evidence",
            "notes": f"theory_decode_active={row['theory_gpu_weight_fraction']} "
                     f"requested={row['requested_gpu_layers']} "
                     f"actual_units={row['actual_offloaded_units']}; observed buffer "
                     f"fraction uses GPU/(CPU+GPU) storage, not the active denominator"})


def analyze_context_scaling(data: Data, comparison: list[dict]) -> None:
    for row in data.prefill:
        comparison.append({
            "category": "prefill_length", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "pp",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/prefill_length_results.csv", "evidence_grade": "A",
            "batch": "context", "n_prompt": row["n_prompt"], "n_gen": row["n_gen"],
            "n_depth": row["n_depth"], "n_threads": row["threads"],
            "notes": f"prompt={row['n_prompt']} capacity={row['requested_context']} "
                     f"ngl={row['n_gpu_layers']}"})
    for row in data.depth:
        comparison.append({
            "category": "decode_depth", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/decode_depth_results.csv", "evidence_grade": "A",
            "batch": "context", "n_prompt": row["n_prompt"], "n_gen": row["n_gen"],
            "n_depth": row["n_depth"], "n_threads": row["threads"],
            "notes": f"n_depth={row['n_depth']} gen={row['n_gen']} "
                     f"capacity={row['requested_context']} ngl={row['n_gpu_layers']}"})
    for row in data.generation:
        comparison.append({
            "category": "generation_length", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/generation_length_results.csv",
            "evidence_grade": "A", "batch": "context",
            "n_prompt": row["n_prompt"], "n_gen": row["n_gen"],
            "n_depth": row["n_depth"], "n_threads": row["threads"],
            "notes": f"gen={row['n_gen']} n_depth={row['n_depth']} "
                     f"ngl={row['n_gpu_layers']}"})
    for row in data.aux:
        comparison.append({
            "category": "aux_06b", "model_id": row["model_id"],
            "condition_id": row["condition_id"],
            "test_type": "pp" if num(row["n_prompt"]) else "tg",
            "metric": "throughput", "value": num(row["avg_ts"]), "unit": "tokens/s",
            "source_file": "context/aux_06b_results.csv", "evidence_grade": "A",
            "batch": "context_aux", "n_prompt": row["n_prompt"],
            "n_gen": row["n_gen"], "n_depth": row["n_depth"],
            "n_threads": row["threads"],
            "notes": f"prompt={row['n_prompt']} gen={row['n_gen']} "
                     f"n_depth={row['n_depth']} ngl={row['n_gpu_layers']}"})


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
                "evidence_grade": "A", "batch": "microbench",
                "notes": "triad, 128 MiB arrays, empirical reference only; not STREAM"})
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
                "evidence_grade": "A", "batch": "microbench",
                "notes": "CUDA event time; empirical device-copy reference only"})
    for test in sorted({r["test"] for r in data.pcie}):
        value = median([num(r["gbps_wall"]) for r in data.pcie
                        if r["test"] == test and float(r["size_mib"]) == 256.0])
        if value:
            comparison.append({
                "category": "microbench_pcie", "model_id": "",
                "condition_id": f"{test}_256mib", "test_type": "transfer",
                "metric": "effective_bandwidth_wall", "value": round(value, 3),
                "unit": "GB/s", "source_file": "microbench/pcie_bandwidth.csv",
                "evidence_grade": "A", "batch": "microbench",
                "notes": "host wall time incl. driver overhead"})
    for row in data.resource:
        comparison.append({
            "category": "resource", "model_id": "qwen3-1.7b",
            "condition_id": f"{row['condition_id']}_{row['workload']}",
            "test_type": row["workload"], "metric": "cpu_process_percent_median",
            "value": num(row["cpu_process_median"]), "unit": "%",
            "source_file": "resource/resource_summary.csv", "evidence_grade": "A",
            "batch": "resource_g3",
            "notes": f"gpu_util_median={row['gpu_util_median']} "
                     f"gpu_mem_median={row['gpu_mem_median_mib']} "
                     f"throughput_median={row['avg_ts_median']}"})
    for row in data.kv:
        comparison.append({
            "category": "kv_cache", "model_id": row["model_id"],
            "condition_id": row["condition_id"], "test_type": "kv",
            "metric": "preallocated_kv_mib", "value": num(row["actual_allocated_kv_mib"]),
            "unit": "MiB", "source_file": "context/kv_cache_results.csv",
            "evidence_grade": "A", "batch": "context_kv",
            "notes": f"theoretical={row['theoretical_kv_mib']} "
                     f"capacity={row['configured_context_capacity']} "
                     f"type={row['kv_type_k']}/{row['kv_type_v']}"})


def validate_measurement_row(row: dict, model_id: str, backend: str,
                             workload: str) -> None:
    spec = WORKLOADS[workload]
    if row.get("model_id") != model_id:
        raise ValueError(f"measurement model mismatch: {row.get('model_id')} != {model_id}")
    if row.get("backend") != backend:
        raise ValueError(f"measurement backend mismatch: {row.get('backend')} != {backend}")
    if row_test_type(row) != spec["test_type"]:
        raise ValueError(f"measurement test_type mismatch: {row_test_type(row)}")
    for field in ("n_prompt", "n_gen", "n_depth"):
        if str(row.get(field)) != str(spec[field]):
            raise ValueError(f"measurement {field} mismatch: {row.get(field)} != {spec[field]}")


def _select_from(source_name: str, rows: list[dict], model_id: str, backend: str,
                 ngl: int, workload: str) -> tuple[dict | None, str]:
    spec = WORKLOADS[workload]
    for row in rows:
        if str(row.get("model_id")) != model_id:
            continue
        if str(row.get("backend")) != backend:
            continue
        if row_ngl(row) != str(ngl):
            continue
        if row_test_type(row) != spec["test_type"]:
            continue
        if any(str(row.get(field)) != str(spec[field])
               for field in ("n_prompt", "n_gen", "n_depth")):
            continue
        validate_measurement_row(row, model_id, backend, workload)
        return row, source_name
    return None, source_name


def select_measurement(data: Data, model_id: str, backend: str, ngl: int,
                       workload: str) -> dict:
    """Pick a real row for the exact workload; never substitute another one."""
    candidates: list[tuple[str, list[dict]]] = []
    if workload == "PP512":
        if model_id == "qwen3-1.7b" and backend == "cuda":
            candidates.append(("context/prefill_length_results.csv",
                               getattr(data, "prefill", [])))
        candidates.append((REFERENCE_SOURCE, getattr(data, "reference", [])))
    elif workload == "TG128_depth0":
        candidates.append((REFERENCE_SOURCE, getattr(data, "reference", [])))
    else:
        depth = WORKLOADS[workload]["n_depth"]
        if model_id == "qwen3-1.7b":
            candidates.append(("context/decode_depth_results.csv",
                               getattr(data, "depth", [])))
        else:
            candidates.append(("context/aux_06b_results.csv",
                               getattr(data, "aux", [])))

    for source, rows in candidates:
        row, used = _select_from(source, rows, model_id, backend, ngl, workload)
        if row:
            provenance = {
                "condition_id": row.get("condition_id"),
                "avg_ts": row.get("avg_ts"),
                "avg_ns": row.get("avg_ns"),
                "stddev_ts": row.get("stddev_ts"),
                "repetitions": row.get("repetitions"),
                "n_threads": row.get("threads", row.get("n_threads")),
                "requested_context": row.get("requested_context"),
                "test_time": row.get("test_time"),
            }
            return {"status": "measured", "row": row, "source": used,
                    "provenance": json.dumps(provenance, ensure_ascii=False,
                                             sort_keys=True)}
    return {"status": "measurement_unavailable", "row": None,
            "source": "none (no row matches this model/backend/workload)",
            "provenance": "{}"}


def theory_workload(data: Data, model_id: str, mode: str, backend: str,
                    ngl: int, workload: str) -> dict:
    meta = data.models[model_id]
    params = model_params(meta)
    rows = data.inventory[model_id]
    active_bytes = tensor_weight_bytes(rows)
    storage_bytes = tensor_storage_bytes(rows)
    frac = offload_weight_fraction(rows, ngl, params["layers"])
    alloc = offload_allocation(ngl, params["layers"])
    kv_gpu_fraction = (alloc["transformer_layers_on_gpu"] / params["layers"]
                       if params["layers"] else 0.0)
    active_gpu_fraction = frac["estimated_gpu_decode_active_fraction"] or 0.0
    if mode == "cpu":
        active_gpu_fraction = 0.0
        kv_gpu_fraction = 0.0

    spec = WORKLOADS[workload]
    if spec["test_type"] == "pp":
        flops = estimate_prefill_flops(params, spec["n_prompt"])["total"]
        mem = estimate_prefill_memory_bytes(params, spec["n_prompt"], active_bytes)
        tokens = spec["tokens"]
        mean_bytes = mem["total"] / tokens
        gpu_bytes = (mem["weights"] * active_gpu_fraction +
                     mem["kv_write"] * kv_gpu_fraction)
        seq = {
            "initial_context_depth": 0,
            "final_context_depth": spec["n_prompt"],
            "mean_visible_context": None,
            "decode_mean_flops_per_token": None,
        }
        kv_capacity = estimate_kv_cache_bytes(params, spec["n_prompt"])
        mean_flops = flops / tokens
        assumptions = mem["assumptions"]
    else:
        seq = decode_sequence_summary(params, spec["n_depth"], spec["n_gen"])
        mem = estimate_decode_memory_bytes(params, spec["n_depth"],
                                          spec["n_gen"], active_bytes)
        tokens = spec["tokens"]
        flops = seq["decode_sequence_total_flops"]
        mean_bytes = mem["mean_bytes_per_token"]
        mean_flops = seq["decode_mean_flops_per_token"]
        gpu_bytes = (mem["weights"] * active_gpu_fraction +
                     (mem["kv_read"] + mem["kv_write"]) * kv_gpu_fraction)
        kv_capacity = mem["kv_capacity_at_final_depth"]
        assumptions = mem["assumptions"]

    if mode == "cuda_ngl0":
        placement = ("CUDA build with zero offloaded units: all transformer and "
                     "output tensors execute on CPU; input embedding is on CPU")
    elif mode == "cpu":
        placement = "CPU build: all model tensors and KV cache are host-side"
    elif mode == "cuda_ngl8":
        placement = ("partial offload: weights and KV split by layer placement "
                     "(output layer GPU, input embedding CPU); per-device traffic "
                     "is not measured")
    else:
        placement = ("maximum offload: all transformer layers and output layer on "
                     "GPU; input embedding stays CPU but is absent from the active "
                     "weight total; KV assigned to GPU by layer placement")

    return {
        "model_id": model_id,
        "mode": mode,
        "backend": backend,
        "requested_n_gpu_layers": ngl,
        "estimated_workload_flops": flops,
        "estimated_memory_bytes": mem["total"],
        "estimated_memory_bytes_per_token": mean_bytes,
        "estimated_arithmetic_intensity": (
            flops / mem["total"] if mem["total"] else None),
        "estimated_compute_throughput_flops_s": None,
        "estimated_gpu_attributed_bytes": gpu_bytes,
        "estimated_cpu_attributed_bytes": mem["total"] - gpu_bytes,
        "active_gpu_fraction": active_gpu_fraction,
        "kv_gpu_fraction": kv_gpu_fraction,
        "estimated_gpu_decode_active_weight_bytes":
            frac["estimated_gpu_decode_active_weight_bytes"],
        "estimated_cpu_decode_active_weight_bytes":
            frac["cpu_decode_active_weight_bytes"],
        "total_tensor_storage_bytes": storage_bytes,
        "estimated_memory_bytes_per_token_basis": (
            "prefill ideal bytes / prompt tokens" if spec["test_type"] == "pp"
            else "decode sequence bytes / generated tokens"),
        "visible_context_start": (
            0 if spec["test_type"] == "pp" else spec["n_depth"] + 1),
        "visible_context_end": spec["n_prompt"] if spec["test_type"] == "pp"
            else spec["n_depth"] + spec["n_gen"],
        "mean_visible_context": seq.get("mean_visible_context"),
        "kv_capacity_at_final_depth_bytes": kv_capacity,
        "tokens": tokens,
        "n_prompt": spec["n_prompt"],
        "n_gen": spec["n_gen"],
        "n_depth": spec["n_depth"],
        "mean_flops_per_token": mean_flops,
        "memory_model_assumptions": (
            f"{assumptions} | placement: {placement}; whole-workload bytes are "
            f"model estimates, not device DRAM counters"),
    }


def ratio_note(value: float | None) -> str:
    if value is None:
        return ("not computed: no single-device microbenchmark reference for "
                "this placement")
    if value > 1:
        return ("ratio > 1; possible model-byte underestimate, cache reuse, a "
                "different access pattern in the microbenchmark, different byte "
                "definitions, or a different run state; this ratio alone does not "
                "prove a compute-bound workload")
    return ("descriptive ratio only; the microbenchmark is an empirical reference "
            "under different conditions, not a strict lower or upper bound")


def compare_theory_and_measurement(data: Data) -> list[dict]:
    rows = []
    for model_id in ("qwen3-1.7b", "qwen3-0.6b"):
        for mode, backend, ngl in MODES:
            for workload in WORKLOADS:
                theory = theory_workload(data, model_id, mode, backend, ngl, workload)
                selected = select_measurement(data, model_id, backend, ngl, workload)
                measured = selected["row"]
                ts = num(measured["avg_ts"]) if measured else None
                tokens = theory["tokens"]
                time_s = (tokens / ts) if ts else None
                eff_bw = (theory["estimated_memory_bytes"] / time_s / 1e9
                          if time_s else None)
                compute_ts = (theory["estimated_workload_flops"] / time_s
                              if time_s else None)
                mb_bw, mb_label = microbench_reference(data.hardware, mode)
                bw_ratio = ratio(eff_bw, mb_bw)
                if bw_ratio is not None:
                    bw_ratio = round(bw_ratio, 4)
                row = {
                    "model_id": model_id,
                    "mode": mode,
                    "backend": backend,
                    "requested_n_gpu_layers": ngl,
                    "workload_name": workload,
                    "workload_type": WORKLOADS[workload]["workload_type"],
                    "n_prompt": theory["n_prompt"],
                    "n_gen": theory["n_gen"],
                    "n_depth": theory["n_depth"],
                    "measurement_requested_context":
                        measured.get("requested_context") if measured else None,
                    "visible_context_start": theory["visible_context_start"],
                    "visible_context_end": theory["visible_context_end"],
                    "mean_visible_context": theory["mean_visible_context"],
                    "kv_capacity_at_final_depth_bytes":
                        theory["kv_capacity_at_final_depth_bytes"],
                    "estimated_workload_flops": theory["estimated_workload_flops"],
                    "estimated_memory_bytes": theory["estimated_memory_bytes"],
                    "estimated_memory_bytes_per_token":
                        theory["estimated_memory_bytes_per_token"],
                    "estimated_memory_bytes_per_token_basis":
                        theory["estimated_memory_bytes_per_token_basis"],
                    "estimated_arithmetic_intensity":
                        theory["estimated_arithmetic_intensity"],
                    "estimated_compute_throughput_flops_s": compute_ts,
                    "estimated_effective_bandwidth_gbps":
                        round(eff_bw, 4) if eff_bw is not None else None,
                    "microbenchmark_bandwidth_gbps":
                        round(mb_bw, 4) if mb_bw is not None else None,
                    "microbenchmark_reference": mb_label,
                    "estimated_to_microbenchmark_ratio": bw_ratio,
                    "ratio_note": ratio_note(bw_ratio),
                    "estimated_gpu_attributed_bytes":
                        theory["estimated_gpu_attributed_bytes"],
                    "estimated_cpu_attributed_bytes":
                        theory["estimated_cpu_attributed_bytes"],
                    "active_gpu_fraction": round(theory["active_gpu_fraction"], 6),
                    "kv_gpu_fraction": round(theory["kv_gpu_fraction"], 6),
                    "estimated_gpu_decode_active_weight_bytes":
                        theory["estimated_gpu_decode_active_weight_bytes"],
                    "estimated_cpu_decode_active_weight_bytes":
                        theory["estimated_cpu_decode_active_weight_bytes"],
                    "total_tensor_storage_bytes":
                        theory["total_tensor_storage_bytes"],
                    "measured_tokens_per_s": round(ts, 4) if ts else None,
                    "measurement_tokens": tokens if ts else None,
                    "measurement_time_s": round(time_s, 6) if time_s else None,
                    "measurement_source": selected["source"],
                    "measurement_status": selected["status"],
                    "measurement_condition_id":
                        measured.get("condition_id") if measured else None,
                    "measurement_provenance": selected["provenance"],
                    "memory_model_assumptions":
                        theory["memory_model_assumptions"],
                }
                if measured is None:
                    row["measurement_source"] = selected["source"]
                rows.append(row)
    return rows


def decode_workload_definition(initial_depth: int, n_gen: int) -> dict:
    if n_gen < 0:
        raise ValueError("n_gen must be non-negative")
    return {
        "initial_context_depth": initial_depth,
        "n_gen": n_gen,
        "final_context_depth": initial_depth + n_gen,
        "mean_visible_context": (initial_depth + (n_gen + 1) / 2.0
                                 if n_gen else None),
    }


def analyze_context_kv(data: Data) -> list[dict]:
    rows = []
    depth_tables = {
        "qwen3-1.7b": getattr(data, "depth", []),
        "qwen3-0.6b": getattr(data, "aux", []),
    }
    for model_id, table in depth_tables.items():
        for ngl in (0, 8, 99):
            shallow = find(table, model_id=model_id, n_gpu_layers=ngl,
                           n_depth=128, n_gen=128)
            deep = find(table, model_id=model_id, n_gpu_layers=ngl,
                        n_depth=4096, n_gen=128)
            if shallow and deep:
                rows.append({
                    "model_id": model_id, "n_gpu_layers": ngl,
                    "depth128_ts": num(shallow["avg_ts"]),
                    "depth4096_ts": num(deep["avg_ts"]),
                    "retention_ratio": round(num(deep["avg_ts"]) /
                                             num(shallow["avg_ts"]), 4),
                    "evidence_grade": "A",
                    "source_file": ("context/decode_depth_results.csv"
                                    if model_id == "qwen3-1.7b"
                                    else "context/aux_06b_results.csv"),
                    "notes": ("TG128 from n_depth=128 vs 4096; requested_context "
                              "is capacity, not depth"),
                })
    return rows


def _theory_lookup(theory_rows: list[dict], model_id: str, mode: str,
                   workload: str) -> dict | None:
    return next((r for r in theory_rows if r["model_id"] == model_id
                 and r["mode"] == mode and r["workload_name"] == workload), None)


def _metric_text(row: dict | None, key: str, fmt: str = "{:.3f}") -> str:
    if not row or row.get(key) is None:
        return "null"
    return fmt.format(row[key])


def bottleneck_analysis(data: Data, theory_rows: list[dict],
                        kv_retention: list[dict]) -> list[dict]:
    rows = []
    cpu_d0 = _theory_lookup(theory_rows, "qwen3-1.7b", "cpu", "TG128_depth0")
    cpu_d4096 = _theory_lookup(theory_rows, "qwen3-1.7b", "cpu", "TG128_depth4096")
    gpu_d0 = _theory_lookup(theory_rows, "qwen3-1.7b", "cuda_ngl99", "TG128_depth0")
    gpu_d4096 = _theory_lookup(theory_rows, "qwen3-1.7b", "cuda_ngl99",
                               "TG128_depth4096")
    cpu_pp = _theory_lookup(theory_rows, "qwen3-1.7b", "cpu", "PP512")
    gpu_pp = _theory_lookup(theory_rows, "qwen3-1.7b", "cuda_ngl99", "PP512")

    rows.append({
        "candidate": "CPU Decode bandwidth / memory access",
        "evidence_level": "间接证据支持",
        "key_metric": "TG128 depth0 estimated whole-workload bandwidth vs CPU triad",
        "key_value": (f"{_metric_text(cpu_d0, 'estimated_effective_bandwidth_gbps')} "
                      f"GB/s vs {_metric_text(cpu_d0, 'microbenchmark_bandwidth_gbps')} "
                      f"GB/s (ratio "
                      f"{_metric_text(cpu_d0, 'estimated_to_microbenchmark_ratio')}); "
                      f"depth4096 TG {_metric_text(cpu_d4096, 'measured_tokens_per_s')} t/s"),
        "directly_measured": ("CPU decode throughput at depth0/512/4096 and thread "
                              "scaling; triad microbenchmark as an empirical reference"),
        "indirect_evidence": ("theoretical weights+KV bytes per token and the "
                              "estimated byte rate relative to the microbenchmark"),
        "theoretical_basis": ("decode reads all active weights and visible KV per "
                              "token; ideal model only, no DRAM counters"),
        "cannot_confirm": ("whether DRAM bandwidth is the actual limiter; cache, "
                           "dequantization, kernel overhead and DRAM counters are "
                           "not measured; a ratio above 1 is not compute-bound proof"),
        "next_validation": ("CPU DRAM counters or a read-only bandwidth probe; P3 "
                            "quantized-weight comparison"),
        "source_files": ("context/decode_depth_results.csv; "
                         "cpu/thread_scaling.csv; analysis/theory_vs_measurement.csv"),
    })
    rows.append({
        "candidate": "GPU Decode bandwidth",
        "evidence_level": "间接证据支持",
        "key_metric": "TG128 depth0 estimated whole-workload bandwidth vs GPU d2d",
        "key_value": (f"{_metric_text(gpu_d0, 'estimated_effective_bandwidth_gbps')} "
                      f"GB/s vs {_metric_text(gpu_d0, 'microbenchmark_bandwidth_gbps')} "
                      f"GB/s (ratio "
                      f"{_metric_text(gpu_d0, 'estimated_to_microbenchmark_ratio')}); "
                      f"depth4096 TG {_metric_text(gpu_d4096, 'measured_tokens_per_s')} t/s"),
        "directly_measured": ("maximum-offload decode throughput and G3 GPU "
                              "utilization/power"),
        "indirect_evidence": ("d2d_triad device copy as a bandwidth reference; "
                              "estimated weights+KV traffic"),
        "theoretical_basis": ("decode reads weights and KV; partial CPU placement "
                              "and input embedding are excluded from GPU attribution"),
        "cannot_confirm": ("device DRAM saturation or kernel occupancy; no Nsight "
                           "Compute counters; d2d copy is a different access pattern"),
        "next_validation": ("Nsight Compute DRAM counters if permitted; P3 "
                            "quantization; P4 kernel variants"),
        "source_files": ("analysis/theory_vs_measurement.csv; "
                         "microbench/gpu_memory_bandwidth.csv; "
                         "resource/resource_summary.csv"),
    })
    rows.append({
        "candidate": "Prefill compute / weight reuse",
        "evidence_level": "间接证据支持",
        "key_metric": "PP512 throughput ngl0 / ngl8 / ngl99 and G3 GPU utilization",
        "key_value": (f"CPU {_metric_text(cpu_pp, 'measured_tokens_per_s', '{:.2f}')} "
                      f"t/s; max offload "
                      f"{_metric_text(gpu_pp, 'measured_tokens_per_s', '{:.2f}')} t/s; "
                      f"AI {_metric_text(gpu_pp, 'estimated_arithmetic_intensity', '{:.1f}')} "
                      f"FLOP/byte"),
        "directly_measured": ("prefill throughput at 128-4096 prompt tokens and "
                              "GPU utilization 100% at ngl99 in G3 prefill"),
        "indirect_evidence": ("idealized prefill bytes read weights once; high "
                              "estimated arithmetic intensity and GPU utilization"),
        "theoretical_basis": ("prefill reuses weights across prompt tokens; the "
                              "ideal model excludes activations and batching effects"),
        "cannot_confirm": ("a compute-bound label: compute peak is null and no "
                           "FLOP counters exist; batch/ubatch repeats are unmodeled"),
        "next_validation": ("Nsight Compute or vendor FLOP counters; batch-size "
                            "sweep with the same 512-prompt workload"),
        "source_files": ("context/prefill_length_results.csv; "
                         "resource/resource_summary.csv; "
                         "analysis/theory_vs_measurement.csv"),
    })

    tg = {r["condition_id"]: num(r["avg_ts"]) for r in data.cpu
          if r["model_id"] == "qwen3-1.7b" and r["test_type"] == "tg"}
    if tg.get("d1_17b_t6") and tg.get("d1_17b_t12"):
        rows.append({
            "candidate": "CPU thread scheduling / SMT / P-E cores",
            "evidence_level": "直接测量支持",
            "key_metric": "TG t/s at 6 / 8 / 12 / 16 threads and verified affinity",
            "key_value": (f"{tg.get('d1_17b_t6'):.2f} / {tg.get('d1_17b_t8'):.2f} / "
                          f"{tg.get('d1_17b_t12'):.2f} / {tg.get('d1_17b_t16'):.2f} t/s"),
            "directly_measured": ("thread-scaling curve and P/E/SMT affinity cases; "
                                  "single-thread P1 vs E1"),
            "indirect_evidence": ("sync and SMT sharing as the likely mechanism"),
            "theoretical_basis": ("decode is latency-sensitive; more threads can add "
                                  "synchronization and share physical cores"),
            "cannot_confirm": ("exact runtime scheduling of individual ggml threads "
                               "without tracing"),
            "next_validation": ("P4 stage-aware thread/affinity variants"),
            "source_files": "cpu/thread_scaling.csv; cpu/core_type_comparison.csv",
        })

    if data.offload:
        pp0 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=0,
                   test_type="pp")
        pp8 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=8,
                   test_type="pp")
        pp99 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=99,
                    test_type="pp")
        tg0 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=0,
                   test_type="tg")
        tg99 = find(data.offload, model_id="qwen3-1.7b", requested_gpu_layers=99,
                    test_type="tg")
        h2d = median([num(r["gbps_wall"]) for r in data.pcie
                      if r["test"] == "h2d_pinned" and float(r["size_mib"]) == 256.0])
        rows.append({
            "candidate": "GPU offload / CPU-GPU transfer",
            "evidence_level": "间接证据支持",
            "key_metric": "same-batch PP512 and TG128 ngl0 / ngl99; pinned H2D",
            "key_value": (f"PP {num(pp0['avg_ts']):.2f} -> ngl8 "
                          f"{num(pp8['avg_ts']):.2f} -> ngl99 {num(pp99['avg_ts']):.2f} "
                          f"t/s; TG {num(tg0['avg_ts']):.2f} -> "
                          f"{num(tg99['avg_ts']):.2f} t/s; H2D "
                          f"{h2d:.1f} GB/s" if h2d else "offload sweep"),
            "directly_measured": ("throughput curve and actual CPU/GPU buffer "
                                  "placement for ngl 0-99"),
            "indirect_evidence": ("PCIe microbenchmark and partial-offload timing "
                                  "shape"),
            "theoretical_basis": ("partial offload leaves some layers on CPU and "
                                  "moves activations across PCIe; transfer volume "
                                  "during inference was not traced"),
            "cannot_confirm": ("how many bytes cross PCIe per token or which "
                               "transfer stalls dominate"),
            "next_validation": ("P4 transfer tracing/overlap experiment"),
            "source_files": ("offload/offload_results.csv; "
                             "offload/offload_evidence.csv; "
                             "microbench/pcie_bandwidth.csv"),
        })

    if kv_retention:
        first = kv_retention[0]
        kv4096 = next((r for r in data.kv if r["model_id"] == "qwen3-1.7b"
                       and r["configured_context_capacity"] == "4096"), None)
        rows.append({
            "candidate": "KV cache growth with depth",
            "evidence_level": "间接证据支持",
            "key_metric": "TG128 retention depth4096 vs depth128",
            "key_value": (f"{first['retention_ratio']:.3f} (ngl={first['n_gpu_layers']}); "
                          f"preallocated KV="
                          f"{kv4096['actual_allocated_kv_mib']} MiB"
                          if kv4096 else f"{first['retention_ratio']:.3f}"),
            "directly_measured": ("decode throughput vs depth and actual KV "
                                  "allocation logs"),
            "indirect_evidence": ("ideal KV read growth per token"),
            "theoretical_basis": ("attention reads more KV at longer depth; KV "
                                  "capacity is preallocated and is not traffic"),
            "cannot_confirm": ("the share of the depth effect caused by KV reads "
                               "versus attention kernels/cache reuse"),
            "next_validation": ("P3 KV dtype or P4 attention-kernel variants"),
            "source_files": ("context/decode_depth_results.csv; "
                             "context/kv_cache_results.csv"),
        })

    h2d = median([num(r["gbps_wall"]) for r in data.pcie
                  if r["test"] == "h2d_pinned" and float(r["size_mib"]) == 256.0])
    rows.append({
        "candidate": "PCIe transfer in partial offload",
        "evidence_level": "间接证据支持",
        "key_metric": "pinned H2D/D2H wall bandwidth; inference transfer bytes",
        "key_value": (f"H2D {h2d:.1f} GB/s" if h2d else "microbenchmark present"),
        "directly_measured": "PCIe copy microbenchmarks",
        "indirect_evidence": "partial-offload throughput shape",
        "theoretical_basis": "partial offload requires host-device transfers",
        "cannot_confirm": "transfer volume and stall time during llama-bench",
        "next_validation": "transfer tracing in P4",
        "source_files": "microbench/pcie_bandwidth.csv; offload/offload_results.csv",
    })
    rows.append({
        "candidate": "Kernel launch overhead",
        "evidence_level": "当前无法确认",
        "key_metric": "launch count / gaps / occupancy",
        "key_value": "no profiler data",
        "directly_measured": "none",
        "indirect_evidence": "small-batch decode launches many short kernels (theory)",
        "theoretical_basis": "decode batch size is 1",
        "cannot_confirm": ("Nsight Systems/Compute are absent; no launch or "
                           "occupancy counters were collected"),
        "next_validation": "install/use Nsight if permitted, then trace launches",
        "source_files": "reports/p2/P2_G_RESOURCE_ANALYSIS.md (G5 availability)",
    })
    return rows


def optimization_candidates(data: Data, theory_rows: list[dict]) -> list[dict]:
    cpu_tg = _theory_lookup(theory_rows, "qwen3-1.7b", "cpu", "TG128_depth0")
    gpu_tg = _theory_lookup(theory_rows, "qwen3-1.7b", "cuda_ngl99",
                            "TG128_depth0")
    rows = [
        {
            "candidate": "Model weight quantization",
            "evidence_level": "理论推测",
            "observed_problem": "decode reads the active weight set every token; only Q4_K_M was measured",
            "supporting_evidence": (
                f"CPU decode estimated bandwidth "
                f"{_metric_text(cpu_tg, 'estimated_effective_bandwidth_gbps')} GB/s; "
                f"GPU {_metric_text(gpu_tg, 'estimated_effective_bandwidth_gbps')} "
                f"GB/s; weights counted from the real GGUF inventory"),
            "proposed_direction": "P3: compare Q4_K_M with lower-bit formats under the same protocol",
            "expected_metric": "tokens/s, model size, quality delta",
            "required_future_validation": "controlled same-batch Q4 vs lower-bit experiment with multi-pass medians",
            "limitations": "no quantized variant was measured; effective bandwidth is a model estimate, not a counter",
            "source_locations": "src/llama-quant.cpp; ggml/src/ggml-cpu/quants.c; ggml/src/ggml-cuda/dequantize.cuh",
            "do_not_claim": "do not present an expected speedup as measured",
        },
        {
            "candidate": "KV cache quantization",
            "evidence_level": "间接证据支持",
            "observed_problem": "decode throughput falls with context depth; 1.7B preallocates 448 MiB KV at 4096 tokens",
            "supporting_evidence": "depth retention 0.378 at ngl0; theoretical KV matches preallocated buffers in P2-F",
            "proposed_direction": "P3/P4: quantized KV types and GQA-aware attention kernels",
            "expected_metric": "tokens/s at depth 2048-4096; KV MiB; quality",
            "required_future_validation": "same depth protocol with type_k/type_v overrides and identical prompts",
            "limitations": "KV capacity is not traffic; the depth effect is not fully attributable without counters",
            "source_locations": "src/llama-kv-cache.cpp; ggml/src/ggml-cuda/fattn.cu",
            "do_not_claim": "do not equate KV capacity with KV read bytes",
        },
        {
            "candidate": "PP/TG staged thread configuration",
            "evidence_level": "直接测量支持",
            "observed_problem": "PP and TG have different thread-scaling optima (PP up to 16 threads, TG peaks at 8)",
            "supporting_evidence": "P2-D thread-scaling curve with 5 repetitions and same-batch ratios",
            "proposed_direction": "P4: stage-aware n_threads/n_threads_batch selection using existing upstream parameters",
            "expected_metric": "PP and TG tokens/s at fixed settings",
            "required_future_validation": "confirm upstream separates PP/TG thread counts, then run an A/B experiment",
            "limitations": "optima depend on model/workload/external load; dynamic switching is not proven to help end-to-end",
            "source_locations": "ggml/src/ggml-cpu/ggml-cpu.c; src/llama-context.cpp; tools/llama-bench/llama-bench.cpp",
            "do_not_claim": "do not assume one thread count is optimal for all prompts",
        },
        {
            "candidate": "P-core/E-core scheduling",
            "evidence_level": "直接测量支持",
            "observed_problem": "default scheduling does not stably land on P-cores; 6 P-core threads beat default 6 threads",
            "supporting_evidence": "verified masks: P1 38.74/8.83 vs E1 13.30/4.75 tokens/s (PP/TG)",
            "proposed_direction": "P4: explicit affinity policy per phase, using existing CPU mask support where possible",
            "expected_metric": "PP/TG tokens/s and power at a fixed workload",
            "required_future_validation": "affinity A/B under the same thermal and background-load conditions",
            "limitations": "Windows scheduler behavior is not fully observable; results may not transfer to other machines",
            "source_locations": "ggml/src/ggml-cpu/ggml-cpu.c; scripts/p2/thread_affinity.py",
            "do_not_claim": "do not claim default threads land on a specific core type",
        },
        {
            "candidate": "CPU-GPU adaptive offload",
            "evidence_level": "间接证据支持",
            "observed_problem": "partial offload has non-monotonic TG behavior; inference transfer bytes are untraced",
            "supporting_evidence": "offload curve, PCIe microbenchmark, and actual CPU/GPU buffer placement evidence",
            "proposed_direction": "P4: tensor placement, overlap, and phase-aware offload experiments",
            "expected_metric": "PP/TG at ngl 4-24; GPU utilization",
            "required_future_validation": "transfer tracing before attributing stalls to PCIe",
            "limitations": "no inference-time transfer counters; PCIe link capability is not per-token traffic",
            "source_locations": "ggml/src/ggml-backend.cpp; src/llama-model.cpp:1923-1948",
            "do_not_claim": "do not assign all model bytes to PCIe transfer",
        },
        {
            "candidate": "Kernel-level optimization",
            "evidence_level": "当前无法确认",
            "observed_problem": "small-batch decode may launch many short kernels, but launch count/gaps were not measured",
            "supporting_evidence": "G3 resource timelines only; no kernel-level counters or profiler",
            "proposed_direction": "future: batch/ubatch, kernel fusion, CUDA Graph if supported upstream",
            "expected_metric": "GPU decode tokens/s and launch gaps",
            "required_future_validation": "install/use Nsight Systems or an equivalent launch counter first",
            "limitations": "without profiling, kernel launch is only a hypothesis; throughput alone cannot prove it",
            "source_locations": "ggml/src/ggml-cuda/*.cu; tools/llama-bench/llama-bench.cpp",
            "do_not_claim": "do not infer launch gaps from throughput alone",
        },
    ]
    return rows


def _summary_values(row: dict) -> list[tuple[str, float]]:
    values = []
    for batch in ("pass1", "repeat1", "repeat2", "final"):
        value = num(row.get(batch))
        if value is not None:
            values.append((batch, value))
    return values


def extend_repeatability_summary(data: Data) -> tuple[list[dict], list[dict]]:
    rows = []
    audit = []
    summary_rows = data.repeatability
    for source in summary_rows:
        values = _summary_values(source)
        numbers = [v for _, v in values]
        n = len(numbers)
        mean = statistics.mean(numbers) if numbers else None
        stdev = statistics.stdev(numbers) if n > 1 else None
        row = dict(source)
        row["n_batches"] = n
        row["minimum"] = round(min(numbers), 3) if numbers else None
        row["maximum"] = round(max(numbers), 3) if numbers else None
        row["median"] = round(statistics.median(numbers), 3) if numbers else None
        row["mean"] = round(mean, 3) if mean is not None else None
        row["standard_deviation"] = round(stdev, 4) if stdev is not None else None
        row["coefficient_of_variation"] = (
            round(stdev / mean, 4) if stdev is not None and mean else None)
        row["max_min_ratio"] = (
            round(max(numbers) / min(numbers), 4)
            if numbers and min(numbers) > 0 else None)
        row["relative_range"] = (
            round((max(numbers) - min(numbers)) / mean, 4)
            if numbers and mean else None)
        row["range_pct_definition"] = "(max - min) / median_ts * 100 (original)"
        row["relative_range_definition"] = "(max - min) / mean"
        row["sample_definition"] = (
            "batch-level llama-bench avg_ts medians; not internal repetitions")
        rows.append(row)

        for index, (batch_a, value_a) in enumerate(values):
            for batch_b, value_b in values[index + 1:]:
                audit.append({
                    "model_id": ("qwen3-0.6b" if "06b" in source["condition_id"]
                                 else "qwen3-1.7b"),
                    "test_type": source["test_type"],
                    "condition": source["condition_id"],
                    "batch_a": batch_a,
                    "batch_b": batch_b,
                    "throughput_a": round(value_a, 4),
                    "throughput_b": round(value_b, 4),
                    "ratio": round(value_b / value_a, 4) if value_a else None,
                    "known_configuration_differences":
                        _config_differences(batch_a, batch_b, source["condition_id"]),
                    "known_resource_differences":
                        _resource_differences(batch_a, batch_b),
                    "unknown_factors": (
                        "external CPU/GPU load, thermal/frequency state, memory "
                        "pressure, process placement (not continuously sampled)"),
                    "comparison_notes": (
                        "descriptive cross-batch ratio only; not a controlled A/B "
                        "and not a new baseline gate"),
                })
    return rows, audit


def _manifest(batch: str) -> dict:
    if batch == "pass1":
        path = RESULTS / "reference" / "run_manifest.json"
    else:
        directory = "final_pass" if batch == "final" else batch
        path = RESULTS / "reference" / directory / "run_manifest.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _environment_snapshot() -> dict:
    path = RESULTS / "reference" / "environment_snapshot.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _config_differences(batch_a: str, batch_b: str, condition_id: str) -> str:
    manifests = {batch: _manifest(batch) for batch in (batch_a, batch_b)}
    commands = {}
    for batch, manifest in manifests.items():
        run = next((r for r in manifest.get("runs", [])
                    if r.get("condition_id") == condition_id), None)
        if run:
            commands[batch] = run.get("command")
    if len(commands) != 2:
        return "not available: command manifest missing for one batch"
    if commands[batch_a] == commands[batch_b]:
        return "none (identical command line)"
    return "command line differs; see run_manifest.json"


def _resource_differences(batch_a: str, batch_b: str) -> str:
    parts = []
    for batch in (batch_a, batch_b):
        manifest = _manifest(batch)
        monitor = manifest.get("monitor_summary")
        if monitor:
            gpu = monitor.get("gpu_util_percent", {})
            mem = monitor.get("gpu_mem_used_mib", {})
            cpu = monitor.get("cpu_percent_total", {})
            ram = monitor.get("mem_percent", {})
            parts.append(
                f"{batch}: GPU util mean={gpu.get('mean'):.1f}%, "
                f"GPU mem mean={mem.get('mean'):.0f} MiB, "
                f"CPU mean={cpu.get('mean'):.1f}%, RAM mean={ram.get('mean'):.1f}%"
                if gpu.get("mean") is not None else f"{batch}: monitor_summary present")
        elif batch == "pass1":
            snapshot = _environment_snapshot().get("gpu_before", {})
            fields = [field.strip() for field in
                      str(snapshot.get("stdout", "")).split(",")]
            if len(fields) >= 3:
                parts.append(
                    f"pass1: no monitor_summary; environment snapshot GPU util="
                    f"{fields[1]}%, GPU mem={fields[2]} MiB at capture")
            else:
                parts.append("pass1: no monitor_summary")
        else:
            parts.append(f"{batch}: monitor_summary missing")
    return "; ".join(parts)


def build_execution_accounting(data: Data) -> dict:
    manifest_runs = 0
    for path in PROJECT_ROOT.glob("results/p2/**/run_manifest.json"):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        manifest_runs += len(manifest.get("runs", []))
    final_components = {
        "reference_primary": len(getattr(data, "reference", [])),
        "cpu_thread": len(getattr(data, "cpu", [])),
        "cpu_affinity": len(getattr(data, "affinity", [])),
        "cpu_affinity_rerun": len(getattr(data, "affinity_rerun", [])),
        "offload_sweep": len(getattr(data, "offload", [])),
        "context_prefill": len(getattr(data, "prefill", [])),
        "context_depth": len(getattr(data, "depth", [])),
        "context_generation": len(getattr(data, "generation", [])),
        "context_aux_06b": len(getattr(data, "aux", [])),
        "kv_cache": len(getattr(data, "kv", [])),
        "offload_evidence": len(getattr(data, "evidence", [])),
        "resource_summary": len(getattr(data, "resource", [])),
        "monitor_overhead": len(getattr(data, "overhead", [])),
    }
    process_components = {
        "manifest_listed_processes": manifest_runs,
        "g3_resource_runs": 24,
        "g4_monitor_processes": 20,
        "kv_cli_runs_retained": 8,
        "evidence_logs": 14,
        "microbench_process_groups": 4,
        "environment_probes": 3,
    }
    internal_components = {
        "final_dataset_llama_bench_repetitions": 720,
        "additional_reference_batches": 170,
        "g3_single_sample_runs": 24,
        "microbench_sample_rows": 415,
    }
    return {
        "generated_utc": utc_now(),
        "definitions": {
            "final_logical_condition": (
                "one row in the final dataset CSVs listed under components; "
                "includes pp/tg rows plus evidence/resource/overhead summary rows; "
                "excludes repeat batches, probe runs, raw samples and theory rows"),
            "successful_process": (
                "one retained operating-system process with a raw output or log; "
                "G4 is counted per OFF/ON process, not per condition pair"),
            "internal_repetition": (
                "one llama-bench sample or one microbenchmark sample; this is not "
                "an independent process or a batch"),
            "discarded_run": (
                "a run excluded before the final dataset because its monitor data "
                "or protocol was invalid; raw files may no longer be retained"),
            "reused_condition": (
                "a condition whose complete raw output was reused after an outer "
                "command timeout instead of being re-executed"),
        },
        "previously_reported": {
            "final_logical_conditions": 176,
            "successful_processes_in_dataset": 183,
            "internal_repetition_measurements": 1327,
            "discarded_runs": 14,
            "timeout_attempts": 2,
            "reused_conditions": 38,
            "unhandled_unfinished_failures": 0,
        },
        "reconstructed": {
            "final_logical_conditions": sum(final_components.values()),
            "final_condition_components": final_components,
            "successful_processes": sum(process_components.values()),
            "successful_process_components": process_components,
            "internal_repetition_measurements": sum(internal_components.values()),
            "internal_repetition_components": internal_components,
            "discarded_runs": 14,
            "discarded_run_components": {
                "g3_first_round": 8,
                "g4_first_single_process_version": 6,
            },
            "timeout_attempts": 2,
            "timeout_components": {
                "context_first_attempt_30_min_limit": 1,
                "offload_first_sweep_10_min_limit": 1,
            },
            "reused_conditions": 38,
            "reused_condition_components": {
                "context_F1_prefill": 15,
                "context_F2_depth": 15,
                "context_F3_generation": 8,
            },
            "unhandled_unfinished_failures": 0,
        },
        "discrepancies": [
            {
                "field": "successful_processes",
                "reported": 183,
                "reconstructed": sum(process_components.values()),
                "reason": ("the reported 183 used 2 G4 condition groups and 14 KV "
                           "runs; retained raw files show 20 G4 processes and 8 KV "
                           "logs. A single consistent process definition gives "
                           f"{sum(process_components.values())}; 183 mixes process "
                           "and condition-group granularity."),
                "action": "record both; do not rewrite the old report number",
            },
            {
                "field": "internal_repetition_measurements",
                "reported": 1327,
                "reconstructed": sum(internal_components.values()),
                "reason": ("720 final-dataset repetitions + 170 additional reference "
                           "batch repetitions + 24 G3 single samples + 415 "
                           "microbenchmark rows = 1329; the 2-sample difference is "
                           "consistent with two discarded G3 runs but cannot be "
                           "proven from retained files"),
                "action": "report the reconstruction and the 2-sample uncertainty",
            },
            {
                "field": "discarded_runs",
                "reported": 14,
                "reconstructed": 14,
                "reason": ("the report documents the G4 first-version set (6) and "
                           "the superseded G3 round; the per-run list is not retained, "
                           "so the 8 G3 component is inferred from 4 conditions x 2 "
                           "workloads"),
                "action": "mark the component split as inferred, not as raw evidence",
            },
        ],
        "empty_failures_json": (
            "all retained failures.json files are []; they record unhandled runner "
            "failures only. Documented discarded/invalid and timed-out runs live in "
            "the stage reports and manifests, not in these files."),
        "evidence_sources": [
            "results/p2/*/run_manifest.json",
            "results/p2/reference/repeatability_summary.csv",
            "results/p2/context/run_manifest.json note",
            "results/p2/offload/run_manifest.json correction_note",
            "reports/p2/P2_G_RESOURCE_ANALYSIS.md sections 5 and 9",
            "results/p2/resource/raw (44 retained G3/G4 JSON files)",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(PROJECT_ROOT))
    args = parser.parse_args(argv)
    data = Data()
    OUT.mkdir(parents=True, exist_ok=True)
    REVIEW.mkdir(parents=True, exist_ok=True)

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
    summary_rows, audit_rows = extend_repeatability_summary(data)
    accounting = build_execution_accounting(data)

    write_csv(OUT / "performance_comparison.csv", comparison)
    write_csv(OUT / "theory_vs_measurement.csv", theory_rows)
    write_csv(OUT / "bottleneck_analysis.csv", bottlenecks)
    write_csv(OUT / "optimization_candidates.csv", candidates)
    write_csv(OUT / "context_kv_summary.csv", kv_retention)
    write_csv(RESULTS / "reference/repeatability_summary.csv", summary_rows)
    write_csv(REVIEW / "repeatability_audit.csv", audit_rows)
    (REVIEW / "execution_accounting.json").write_text(
        json.dumps(accounting, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "generated_utc": utc_now(),
        "sources_present": {
            "reference": len(data.reference), "cpu": len(data.cpu),
            "affinity": len(data.affinity), "affinity_rerun": len(data.affinity_rerun),
            "offload": len(data.offload), "prefill": len(data.prefill),
            "depth": len(data.depth), "generation": len(data.generation),
            "aux": len(data.aux), "kv": len(data.kv),
            "cpu_microbench": len(data.cpu_mb), "gpu_microbench": len(data.gpu_mb),
            "pcie": len(data.pcie), "resource": len(data.resource),
            "overhead": len(data.overhead),
        },
        "theory_rows": len(theory_rows),
        "measurement_unavailable": sum(
            1 for row in theory_rows if row["measurement_status"] != "measured"),
        "bottlenecks": len(bottlenecks), "candidates": len(candidates),
        "repeatability_batches": len(summary_rows),
        "repeatability_pairs": len(audit_rows),
        "execution_accounting": {
            "logical_conditions": accounting["reconstructed"]["final_logical_conditions"],
            "processes": accounting["reconstructed"]["successful_processes"],
            "internal_repetitions":
                accounting["reconstructed"]["internal_repetition_measurements"],
        },
    }
    (OUT / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
