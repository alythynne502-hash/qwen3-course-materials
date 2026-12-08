"""Build P3 support-matrix and resource-usage deliverables from measured data.

Support rows come from real E1 llama-cli runs (status and logged K/V types).
Resource rows aggregate the process-tree RSS and device-wide GPU memory sampled
by p3_benchmark; device-wide GPU memory may include unrelated workloads.
"""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SUPPORT_FIELDS = [
    "model_id", "backend", "key_type", "value_type", "flash_attn_requested",
    "flash_attn_logged", "capacity_conditions", "ok_conditions", "status",
    "actual_k", "actual_v", "evidence_file", "note",
]
RESOURCE_FIELDS = [
    "condition_id", "experiment", "model_id", "quantization", "backend",
    "workload", "n_depth", "passes", "duration_median_s",
    "process_peak_rss_mib", "gpu_device_mem_peak_mib",
    "gpu_mem_before_mib", "gpu_mem_after_mib",
    "cpu_util_percent_peak", "gpu_util_percent_peak",
    "gpu_power_w_peak", "gpu_temp_c_peak", "note",
]


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{key: row.get(key) for key in fields} for row in rows])


def number(value):
    if value in (None, "", "None", "null"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def support_matrix() -> list[dict]:
    rows = read_csv(ROOT / "results/p3/kv/kv_capacity_results.csv")
    groups = defaultdict(list)
    for row in rows:
        groups[(row["model_id"], row["backend"], row["key_type_requested"],
                row["value_type_requested"])].append(row)
    output = []
    for (model_id, backend, key_type, value_type), group in sorted(groups.items()):
        ok = [row for row in group if row.get("status") == "ok"]
        first = ok[0] if ok else group[0]
        output.append({
            "model_id": model_id, "backend": backend,
            "key_type": key_type, "value_type": value_type,
            "flash_attn_requested": "on",
            "flash_attn_logged": first.get("flash_attention"),
            "capacity_conditions": len(group), "ok_conditions": len(ok),
            "status": "supported" if len(ok) == len(group) else "unsupported",
            "actual_k": first.get("key_type_actual"),
            "actual_v": first.get("value_type_actual"),
            "evidence_file": first.get("raw_file"),
            "note": ("real llama-cli context initialization; quantized V cache "
                     "requires Flash Attention"),
        })
    return output


def resource_rows(rows: list[dict], experiment: str) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        if row.get("status") != "ok":
            continue
        if experiment and row.get("experiment") != experiment:
            continue
        groups[row["condition_id"]].append(row)
    output = []
    for condition_id, group in sorted(groups.items()):
        rss = [number(row.get("process_peak_rss_bytes")) for row in group]
        gpu = [number(row.get("gpu_device_mem_peak_mib")) for row in group]
        durations = [number(row.get("duration_s")) for row in group]
        cpu = [number(row.get("cpu_util_percent_peak")) for row in group]
        util = [number(row.get("gpu_util_percent_peak")) for row in group]
        power = [number(row.get("gpu_power_w_peak")) for row in group]
        temp = [number(row.get("gpu_temp_c_peak")) for row in group]
        rss = [v for v in rss if v is not None]
        gpu = [v for v in gpu if v is not None]
        durations = [v for v in durations if v is not None]
        cpu = [v for v in cpu if v is not None]
        util = [v for v in util if v is not None]
        power = [v for v in power if v is not None]
        temp = [v for v in temp if v is not None]
        first = group[0]
        output.append({
            "condition_id": condition_id,
            "experiment": first.get("experiment"),
            "model_id": first.get("model_id"),
            "quantization": first.get("quantization"),
            "backend": first.get("backend"),
            "workload": first.get("workload"),
            "n_depth": first.get("n_depth"),
            "passes": len(group),
            "duration_median_s": statistics.median(durations) if durations else None,
            "process_peak_rss_mib": round(max(rss) / (1024 * 1024), 1) if rss else None,
            "gpu_device_mem_peak_mib": max(gpu) if gpu else None,
            "gpu_mem_before_mib": first.get("gpu_mem_before_mib"),
            "gpu_mem_after_mib": first.get("gpu_mem_after_mib"),
            "cpu_util_percent_peak": max(cpu) if cpu else None,
            "gpu_util_percent_peak": max(util) if util else None,
            "gpu_power_w_peak": max(power) if power else None,
            "gpu_temp_c_peak": max(temp) if temp else None,
            "note": ("RSS is benchmark process-tree peak; CPU is system-wide "
                     "psutil utilization; GPU memory/util/power/temp are "
                     "device-wide and may include other workloads"),
        })
    return output


def main() -> int:
    support = support_matrix()
    write_csv(ROOT / "results/p3/kv/kv_support_matrix.csv", support, SUPPORT_FIELDS)

    weight_rows = read_csv(ROOT / "results/p3/weight/weight_performance.csv")
    weight_rows += read_csv(ROOT / "results/p3/weight/context_performance.csv")
    weight_rows += read_csv(ROOT / "results/p3/weight/offload_performance.csv")
    write_csv(ROOT / "results/p3/weight/resource_usage.csv",
              resource_rows(weight_rows, None), RESOURCE_FIELDS)

    kv_rows = read_csv(ROOT / "results/p3/kv/kv_decode_performance.csv")
    kv_rows += read_csv(ROOT / "results/p3/kv/kv_decode_supplementary.csv")
    kv_rows += read_csv(ROOT / "results/p3/kv/kv_prefill_performance.csv")
    write_csv(ROOT / "results/p3/kv/resource_usage.csv",
              resource_rows(kv_rows, None), RESOURCE_FIELDS)

    print(f"{len(support)} support rows; "
          f"{len(weight_rows)} weight rows read; {len(kv_rows)} kv rows read")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
