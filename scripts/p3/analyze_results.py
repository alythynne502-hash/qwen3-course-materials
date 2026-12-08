"""Aggregate P3 measurements, repeatability, speedups and Pareto candidates.

Primary descriptive performance is the median of independent process passes
(three passes per condition); llama-bench internal repetitions are kept as a
separate variance source. Missing metrics stay null and are never filled with
zero.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/p3/analysis"
KIB = 1024.0


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def number(value):
    if value in (None, "", "None", "null"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def integers(value):
    return int(value) if value not in (None, "", "None") else None


def pass_statistics(values: list[float]) -> dict:
    values = [v for v in values if v is not None]
    if not values:
        return {"passes": 0, "median": None, "mean": None, "sd": None,
                "cv": None, "min": None, "max": None,
                "relative_range": None}
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if len(values) > 1 else None
    return {
        "passes": len(values), "median": statistics.median(values),
        "mean": mean, "sd": sd, "cv": (sd / mean if sd is not None and mean else None),
        "min": min(values), "max": max(values),
        "relative_range": ((max(values) - min(values)) / mean if mean else None),
    }


def grouped(rows: list[dict], keys: tuple[str, ...]) -> dict[tuple, list[dict]]:
    groups = defaultdict(list)
    for row in rows:
        if row.get("status") != "ok" or number(row.get("avg_ts")) is None:
            continue
        groups[tuple(row.get(k) for k in keys)].append(row)
    return groups


def weight_rows() -> list[dict]:
    rows = read_csv(ROOT / "results/p3/weight/weight_performance.csv")
    rows += read_csv(ROOT / "results/p3/weight/context_performance.csv")
    rows += read_csv(ROOT / "results/p3/weight/offload_performance.csv")
    return rows


def dedupe(rows: list[dict]) -> list[dict]:
    """Drop re-used rows that point at the same raw process result."""
    seen, output = set(), []
    for row in rows:
        identity = row.get("raw_file") or (row.get("condition_id"),
                                           row.get("pass_index"))
        if identity in seen:
            continue
        seen.add(identity)
        output.append(row)
    return output


def summary_rows(rows: list[dict], keys: tuple[str, ...],
                 extra: dict | None = None) -> list[dict]:
    output = []
    for key, group in sorted(grouped(dedupe(rows), keys).items()):
        stats = pass_statistics([number(r["avg_ts"]) for r in group])
        internal = [number(r["stddev_ts"]) for r in group]
        output.append({
            **dict(zip(keys, key)),
            **(extra or {}),
            **stats,
            "internal_sd_median": statistics.median(
                [v for v in internal if v is not None]) if any(
                    v is not None for v in internal) else None,
            "processes": len(group),
        })
    return output


def storage_rows() -> dict[tuple, dict]:
    rows = read_csv(ROOT / "results/p3/storage/model_storage.csv")
    return {(r["model_id"], r["quantization"]): r for r in rows}


def compute_speedups(rows: list[dict], storage: dict) -> list[dict]:
    by_key = {}
    for row in rows:
        key = (row["model_id"], row["quantization"], row["backend"],
               row["workload"])
        by_key[key] = row["median"]
    output = []
    for row in rows:
        key = (row["model_id"], row["quantization"], row["backend"],
               row["workload"])
        f16 = by_key.get((row["model_id"], "F16", row["backend"], row["workload"]))
        q4 = by_key.get((row["model_id"], "Q4_K_M", row["backend"], row["workload"]))
        output.append({
            "model_id": row["model_id"], "quantization": row["quantization"],
            "backend": row["backend"], "workload": row["workload"],
            "median_ts": row["median"],
            "speedup_vs_f16": (row["median"] / f16
                               if row["median"] and f16 else None),
            "speedup_vs_q4_k_m": (row["median"] / q4
                                  if row["median"] and q4 else None),
            "file_bytes": (integers(storage.get(
                (row["model_id"], row["quantization"]), {}).get("file_bytes"))),
        })
    return output


def quality_summary() -> list[dict]:
    rows = read_csv(ROOT / "results/p3/quality/weight_perplexity.csv")
    rows += read_csv(ROOT / "results/p3/quality/kv_perplexity.csv")
    output = []
    for row in rows:
        if row.get("status") != "ok":
            continue
        output.append({
            "experiment": row["experiment"], "model_id": row["model_id"],
            "quantization": row["quantization"],
            "context": integers(row["context_length"]), "type_k": row["type_k"],
            "type_v": row["type_v"], "ppl": number(row["ppl"]),
            "ppl_stderr": number(row["ppl_stderr"]), "nll": number(row["nll"]),
            "reference_ppl": number(row["reference_ppl"]),
            "delta_nll": number(row["delta_nll"]),
            "ppl_relative_change": number(row["ppl_relative_change"]),
            "evaluated_tokens": integers(row["evaluated_tokens"]),
        })
    return output


def capacity_rows() -> list[dict]:
    rows = read_csv(ROOT / "results/p3/kv/kv_capacity_results.csv")
    return [r for r in rows if r.get("status") == "ok"]


def pareto_weight(storage: dict, speed: list[dict], quality: list[dict]) -> list[dict]:
    quality_by = {(q["model_id"], q["quantization"]): q["ppl"]
                  for q in quality if q["experiment"] == "F1"}
    rows = []
    by_scope = defaultdict(list)
    for row in speed:
        if row["workload"] not in ("pp512", "tg128_d0"):
            continue
        by_scope[(row["model_id"], row["backend"])].append(row)
    for (model_id, backend), group in by_scope.items():
        merged = defaultdict(dict)
        for row in group:
            merged[row["quantization"]][row["workload"]] = row["median_ts"]
        for quant, payload in merged.items():
            ppl = quality_by.get((model_id, quant))
            storage_bytes = integers(
                storage.get((model_id, quant), {}).get("file_bytes"))
            if None in (payload.get("pp512"), payload.get("tg128_d0"),
                        storage_bytes, ppl):
                continue
            rows.append({
                "analysis_scope": f"{model_id}/{backend}/weight_quantization",
                "model_id": model_id, "backend": backend, "quantization": quant,
                "kv_variant": "f16/f16",
                "decode_ts": payload["tg128_d0"],
                "prefill_ts": payload["pp512"],
                "storage_bytes": storage_bytes,
                "kv_bytes": None, "ppl": ppl, "quality_available": True,
            })
    return pareto_front(rows)


def pareto_kv(speed: list[dict], quality: list[dict],
              capacity: list[dict]) -> list[dict]:
    quality_by = {(q["context"], q["type_k"], q["type_v"]): q["ppl"]
                  for q in quality if q["experiment"] == "F2"}
    kv_bytes = {(r["backend"], r["requested_context"], r["key_type_requested"],
                 r["value_type_requested"]):
                integers(r["actual_kv_bytes"]) for r in capacity
                if r["model_id"] == "qwen3-1.7b"}
    rows = []
    by_scope = defaultdict(list)
    for row in speed:
        if row["model_id"] != "qwen3-1.7b" or row["quantization"] != "Q4_K_M":
            continue
        if row["workload"] not in ("tg128_d4096", "pp2048"):
            continue
        by_scope[(row["backend"], row["type_k"], row["type_v"])].append(row)
    for (backend, type_k, type_v) in by_scope:
        merged = defaultdict(dict)
        for row in speed:
            if (row["backend"], row["type_k"], row["type_v"]) != (backend, type_k, type_v):
                continue
            if row["workload"] in ("tg128_d4096", "pp2048"):
                merged[row["workload"]] = row["median"]
        ppl = quality_by.get((4096, type_k, type_v))
        kv = kv_bytes.get((backend, 4096, type_k, type_v))
        if None in (merged.get("tg128_d4096"), merged.get("pp2048"), ppl, kv):
            continue
        rows.append({
            "analysis_scope": "qwen3-1.7b/Q4_K_M/kv_quantization",
            "model_id": "qwen3-1.7b", "backend": backend,
            "quantization": "Q4_K_M", "kv_variant": f"{type_k}/{type_v}",
            "decode_ts": merged["tg128_d4096"], "prefill_ts": merged["pp2048"],
            "storage_bytes": None, "kv_bytes": kv, "ppl": ppl,
            "quality_available": True,
        })
    return pareto_front(rows)


def pareto_front(rows: list[dict]) -> list[dict]:
    front = []
    for candidate in rows:
        dominated = False
        for other in rows:
            if other is candidate or other["analysis_scope"] != candidate["analysis_scope"]:
                continue
            no_worse = (
                other["decode_ts"] >= candidate["decode_ts"]
                and other["prefill_ts"] >= candidate["prefill_ts"]
                and (other["storage_bytes"] is None or candidate["storage_bytes"] is None
                     or other["storage_bytes"] <= candidate["storage_bytes"])
                and (other["kv_bytes"] is None or candidate["kv_bytes"] is None
                     or other["kv_bytes"] <= candidate["kv_bytes"])
                and other["ppl"] <= candidate["ppl"])
            strictly = (
                other["decode_ts"] > candidate["decode_ts"]
                or other["prefill_ts"] > candidate["prefill_ts"]
                or (other["storage_bytes"] is not None
                    and candidate["storage_bytes"] is not None
                    and other["storage_bytes"] < candidate["storage_bytes"])
                or (other["kv_bytes"] is not None and candidate["kv_bytes"] is not None
                    and other["kv_bytes"] < candidate["kv_bytes"])
                or other["ppl"] < candidate["ppl"])
            if no_worse and strictly:
                dominated = True
                break
        row = dict(candidate)
        row["pareto_optimal"] = not dominated
        row["objectives"] = ("max decode, max prefill, min storage, min KV, "
                             "min PPL; quality present for all compared rows")
        front.append(row)
    return front


def quality_budget_rows(speed: list[dict], quality: list[dict]) -> list[dict]:
    quality_by = {(q["model_id"], q["quantization"]): q["ppl_relative_change"]
                  for q in quality if q["experiment"] == "F1"}
    decode = {(r["model_id"], r["quantization"], r["backend"]): r["median"]
              for r in speed if r["workload"] == "tg128_d0"}
    rows = []
    for budget in (0.01, 0.03, 0.05):
        for model_id in ("qwen3-1.7b", "qwen3-0.6b"):
            for backend in ("cpu", "cuda_ngl99"):
                candidates = [
                    (r["quantization"], decode.get((model_id, r["quantization"], backend)))
                    for r in speed
                    if r["model_id"] == model_id and r["backend"] == backend
                    and r["workload"] == "tg128_d0"
                    and (model_id, r["quantization"]) in quality_by
                    and quality_by[(model_id, r["quantization"])] is not None
                    and quality_by[(model_id, r["quantization"])] <= budget
                    and decode.get((model_id, r["quantization"], backend)) is not None
                ]
                best = max(candidates, key=lambda item: item[1]) if candidates else (None, None)
                rows.append({
                    "budget": budget, "model_id": model_id, "backend": backend,
                    "best_quantization": best[0], "decode_ts": best[1],
                    "ppl_relative_change": (quality_by.get((model_id, best[0]))
                                            if best[0] else None),
                    "note": ("descriptive scenario, not a gate; fastest measured "
                             "configuration meeting the budget"),
                })
    return rows


def repeatability_rows(weight_raw: list[dict], kv_raw: list[dict]) -> list[dict]:
    output = []
    source = ([("weight", r) for r in weight_raw if r.get("experiment") == "D1"]
              + [("kv", r) for r in kv_raw if r.get("experiment") == "E2"])
    groups = defaultdict(list)
    for scope, row in source:
        if row.get("status") != "ok" or number(row.get("avg_ts")) is None:
            continue
        groups[(scope, row["condition_id"])].append(row)
    for (scope, cid), group in sorted(groups.items()):
        stats = pass_statistics([number(r["avg_ts"]) for r in group])
        internal = [number(r["stddev_ts"]) for r in group
                    if number(r["stddev_ts"]) is not None]
        output.append({
            "scope": scope, "condition_id": cid,
            "measurement": "independent_process_passes", **stats,
            "internal_sd_median": statistics.median(internal) if internal else None,
            "batches": len({r.get("batch_id") for r in group}),
        })
    return output


def main(argv: list[str] | None = None) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    storage = storage_rows()
    weight = summary_rows(weight_rows(),
                          ("model_id", "quantization", "backend", "workload"))
    speed = compute_speedups(weight, storage)
    kv_raw = read_csv(ROOT / "results/p3/kv/kv_decode_performance.csv")
    kv_raw += read_csv(ROOT / "results/p3/kv/kv_decode_supplementary.csv")
    kv_raw += read_csv(ROOT / "results/p3/kv/kv_prefill_performance.csv")
    kv = summary_rows(kv_raw, ("model_id", "quantization", "backend",
                               "type_k", "type_v", "workload", "n_depth"))
    quality = quality_summary()
    capacity = capacity_rows()
    fit_checks = [r for r in read_csv(
        ROOT / "results/p3/kv/kv_context_fit_check.csv")
        if r.get("status") == "ok"]

    def write(name, rows):
        if not rows:
            return
        path = OUT / name
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    write("weight_summary.csv", weight)
    write("kv_summary.csv", kv)
    write("quality_summary.csv", quality)
    write("speedup_comparison.csv", speed)
    write("repeatability_summary.csv", repeatability_rows(
        read_csv(ROOT / "results/p3/weight/weight_performance.csv"), kv_raw))
    pareto = pareto_weight(storage, speed, quality) + pareto_kv(kv, quality, capacity)
    write("pareto_front.csv", pareto)
    budgets = quality_budget_rows(weight, quality)
    write("quality_budget_sensitivity.csv", budgets)

    recommendations = []
    decode = [r for r in weight if r["workload"] == "tg128_d0"
              and r["model_id"] == "qwen3-1.7b"]
    for backend, label in (("cpu", "CPU"), ("cuda_ngl99", "GPU")):
        measured = [r for r in decode if r["backend"] == backend]
        fastest = max(measured, key=lambda r: r["median"] or -1) if measured else None
        recommendations.append({
            "category": f"{label} high throughput",
            "model_id": "qwen3-1.7b",
            "quantization": fastest["quantization"] if fastest else None,
            "kv_variant": "f16/f16", "backend": backend,
            "evidence": (f"fastest measured decode at depth 0: "
                         f"{fastest['median']:.2f} t/s" if fastest and fastest["median"]
                         else "no measured decode condition"),
        })
        rows = [b for b in budgets if b["backend"] == backend
                and b["budget"] == 0.01 and b["model_id"] == "qwen3-1.7b"]
        best = max(rows, key=lambda r: r["decode_ts"] or -1) if rows else None
        recommendations.append({
            "category": f"{label} high quality",
            "model_id": "qwen3-1.7b",
            "quantization": best["best_quantization"] if best else None,
            "kv_variant": "f16/f16", "backend": backend,
            "evidence": ("fastest measured decode at depth 0 under a 1% PPL "
                         "budget" if best and best["best_quantization"]
                         else "no measured configuration met the 1% budget"),
        })
        trade = [b for b in budgets if b["backend"] == backend
                 and b["budget"] == 0.03 and b["model_id"] == "qwen3-1.7b"]
        best_trade = max(trade, key=lambda r: r["decode_ts"] or -1) if trade else None
        recommendations.append({
            "category": f"{label} performance-quality tradeoff",
            "model_id": "qwen3-1.7b",
            "quantization": best_trade["best_quantization"] if best_trade else None,
            "kv_variant": "f16/f16", "backend": backend,
            "evidence": ("fastest measured decode at depth 0 under a 3% PPL "
                         "budget" if best_trade and best_trade["best_quantization"]
                         else "no measured configuration met the 3% budget"),
        })
    cap = [c for c in capacity if c["backend"] == "cuda_ngl99"
           and c["requested_context"] == 8192 and c["model_id"] == "qwen3-1.7b"]
    if cap:
        smallest = min(cap, key=lambda r: integers(r["actual_kv_bytes"]) or 1 << 60)
        recommendations.append({
            "category": "long-context low memory",
            "model_id": "qwen3-1.7b",
            "quantization": smallest["quantization"],
            "kv_variant": f"{smallest['key_type_requested']}/{smallest['value_type_requested']}",
            "backend": "cuda_ngl99",
            "evidence": (f"smallest measured 8192-context KV buffer: "
                         f"{smallest['actual_kv_bytes']} bytes"),
        })
    write("recommended_configurations.csv", recommendations)

    manifest = {
        "weight_conditions": len(weight), "kv_conditions": len(kv),
        "quality_conditions": len(quality),
        "capacity_conditions": len(capacity),
        "context_fit_conditions": len(fit_checks),
        "context_fit_all_sufficient": bool(fit_checks) and all(
            integers(r["actual_context_capacity"]) >= 8320 for r in fit_checks),
        "pareto_rows": len(pareto),
        "pareto_optimal": sum(1 for r in pareto if r["pareto_optimal"]),
    }
    (OUT / "analysis_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
