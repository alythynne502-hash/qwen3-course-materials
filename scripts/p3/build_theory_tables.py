"""Build P3 theory tables from verified GGUF metadata and storage measurements.

KV rows are ideal block-layout estimates, not allocated buffers. Observed
capacity rows are joined from E1 when available so theory and measurement stay
separate columns. Weight traffic is an ideal lower bound: one full read of the
stored weight tensors per evaluated token, excluding KV reads and compute.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
LLAMA_ROOT = PROJECT_ROOT / "llama.cpp"
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))
sys.path.insert(0, str(ROOT / "scripts/p3"))

import gguf  # noqa: E402
from quantization_model import estimate_kv_capacity  # noqa: E402

KV_CONTEXTS = (1024, 4096, 8192, 8320)
WORKLOADS = (("pp512", 512, 1), ("tg128_d0", 128, 128))


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def read_metadata(model_path: Path) -> dict:
    reader = gguf.GGUFReader(str(model_path))

    def value(key):
        field = reader.fields.get(key)
        if field is None:
            raise KeyError(key)
        contents = field.contents()
        return contents[0] if isinstance(contents, list) else contents

    return {
        "block_count": int(value("qwen3.block_count")),
        "attention_head_count_kv": int(value("qwen3.attention.head_count_kv")),
        "key_head_dimension": int(value("qwen3.attention.key_length")),
        "value_head_dimension": int(value("qwen3.attention.value_length")),
    }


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


def kv_theory_rows(variants: dict, config: dict) -> list[dict]:
    observed = read_csv(ROOT / "results/p3/kv/kv_capacity_results.csv")
    by_actual = {(row["model_id"], row["backend"], int(row["requested_context"]),
                  row["key_type_requested"], row["value_type_requested"]): row
                 for row in observed if row.get("status") == "ok"}
    rows = []
    for model in variants["models"]:
        metadata = read_metadata(resolve(model["source_gguf"]))
        for kv in config["kv_variants"]:
            for context in KV_CONTEXTS:
                estimate = estimate_kv_capacity(
                    metadata, context, kv["type_k"], kv["type_v"])
                cpu = by_actual.get((model["model_id"], "cpu", context,
                                     kv["type_k"], kv["type_v"]))
                cuda = by_actual.get((model["model_id"], "cuda_ngl99", context,
                                      kv["type_k"], kv["type_v"]))
                rows.append({
                    "model_id": model["model_id"],
                    "key_type": kv["type_k"], "value_type": kv["type_v"],
                    "context_length": context,
                    "bytes_per_token": estimate["bytes_per_token"],
                    "kib_per_token": round(estimate["kib_per_token"], 4),
                    "theoretical_bytes": estimate["total_bytes"],
                    "theoretical_mib": round(estimate["total_mib"], 4),
                    "actual_cpu_kv_bytes": (cpu or {}).get("actual_kv_bytes"),
                    "actual_cpu_cells": (cpu or {}).get("actual_context_capacity"),
                    "actual_cuda_kv_bytes": (cuda or {}).get("actual_kv_bytes"),
                    "actual_cuda_cells": (cuda or {}).get("actual_context_capacity"),
                    "actual_cuda_relative_error": (cuda or {}).get("padding_ratio"),
                    "definition": estimate["definition"],
                    "note": ("ideal GGML block layout; observed columns come from "
                             "E1 verbose llama-cli logs"),
                })
    return rows


def weight_traffic_rows(variants: dict) -> list[dict]:
    storage = {(row["model_id"], row["quantization"]): row
               for row in read_csv(ROOT / "results/p3/storage/model_storage.csv")}
    kv_per_token = {}
    for model in variants["models"]:
        metadata = read_metadata(resolve(model["source_gguf"]))
        kv_per_token[model["model_id"]] = estimate_kv_capacity(
            metadata, 1, "f16", "f16")["bytes_per_token"]
    rows = []
    for model in variants["models"]:
        for quantization in model["target_quantizations"]:
            record = storage.get((model["model_id"], quantization))
            if not record or not record.get("tensor_storage_bytes"):
                continue
            tensor_bytes = int(record["tensor_storage_bytes"])
            for workload, tokens, weight_passes in WORKLOADS:
                rows.append({
                    "model_id": model["model_id"],
                    "quantization": quantization,
                    "tensor_storage_bytes": tensor_bytes,
                    "file_bytes": record.get("file_bytes"),
                    "workload": workload,
                    "evaluated_tokens": tokens,
                    "weight_passes": weight_passes,
                    "theoretical_weight_read_bytes": tensor_bytes * weight_passes,
                    "theoretical_weight_read_mib": round(
                        tensor_bytes * weight_passes / (1024.0 * 1024.0), 3),
                    "kv_bytes_per_token_f16": kv_per_token[model["model_id"]],
                    "note": ("lower bound: prefill streams weights once per batch, "
                             "decode once per token; KV reads, compute and cache "
                             "effects excluded"),
                })
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    kv_rows = kv_theory_rows(variants, config)
    weight_rows = weight_traffic_rows(variants)
    out = ROOT / "results/p3/theory"
    write_csv(out / "kv_capacity_estimates.csv", kv_rows,
              list(kv_rows[0]) if kv_rows else ["model_id"])
    write_csv(out / "weight_traffic_estimates.csv", weight_rows,
              list(weight_rows[0]) if weight_rows else ["model_id"])
    print(f"{len(kv_rows)} KV theory rows, {len(weight_rows)} weight rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
