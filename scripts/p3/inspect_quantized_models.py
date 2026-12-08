"""Inspect every P3 GGUF variant and write storage/tensor-distribution tables.

The inspection reads GGUF metadata only (no weight loading). It checks that all
variants of one model share architecture, tokenizer size and tensor names, while
separating stored elements from logical parameters.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
LLAMA_ROOT = PROJECT_ROOT / "llama.cpp"
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))
sys.path.insert(0, str(ROOT / "scripts/p2"))
sys.path.insert(0, str(ROOT / "scripts/p3"))

import gguf  # noqa: E402
from inspect_model import parameter_statistics  # noqa: E402
from quantization_model import (  # noqa: E402
    compression_ratio, effective_file_bits_per_logical_parameter,
    effective_storage_bpw, storage_reduction,
)

STORAGE_FIELDS = [
    "model_id", "quantization", "file_path", "file_bytes", "tensor_count",
    "stored_elements", "logical_parameters", "tensor_storage_bytes",
    "effective_tensor_bpw", "effective_file_bits_per_logical_parameter",
    "compression_ratio_vs_f16", "storage_reduction_vs_f16",
    "embedding_bytes", "output_bytes", "tensor_type_counts",
    "architecture_ok", "tokenizer_vocab", "status", "error",
]
DIST_FIELDS = ["model_id", "quantization", "tensor_type", "tensor_count",
               "elements", "storage_bytes", "byte_share"]


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def variant_path(model: dict, quantization: str) -> Path:
    if quantization.upper() == "F16":
        return resolve(model["source_gguf"])
    prefix = {"qwen3-1.7b": "Qwen3-1.7B", "qwen3-0.6b": "Qwen3-0.6B"}.get(
        model["model_id"], model["model_id"])
    return resolve(model["output_dir"]) / f"{prefix}-{quantization}.gguf"


def read_source_tie(model: dict) -> bool | None:
    path = resolve(model["source_dir"]) / "config.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    tie = data.get("tie_word_embeddings")
    return tie if isinstance(tie, bool) else None


def inspect_variant(model: dict, quantization: str, tie: bool | None) -> tuple[dict, list[dict]]:
    path = variant_path(model, quantization)
    record = {
        "model_id": model["model_id"], "quantization": quantization,
        "file_path": str(path), "file_bytes": None, "tensor_count": None,
        "stored_elements": None, "logical_parameters": None,
        "tensor_storage_bytes": None, "effective_tensor_bpw": None,
        "effective_file_bits_per_logical_parameter": None,
        "compression_ratio_vs_f16": None, "storage_reduction_vs_f16": None,
        "embedding_bytes": None, "output_bytes": None, "tensor_type_counts": None,
        "architecture_ok": None, "tokenizer_vocab": None, "status": "missing",
        "error": None,
    }
    if not path.exists():
        record["error"] = "file missing"
        return record, []
    try:
        reader = gguf.GGUFReader(str(path))
        tensors = []
        type_counts = Counter()
        elements_by_type = defaultdict(int)
        bytes_by_type = defaultdict(int)
        for tensor in reader.tensors:
            type_name = gguf.GGMLQuantizationType(tensor.tensor_type).name
            type_counts[type_name] += 1
            elements_by_type[type_name] += int(tensor.n_elements)
            bytes_by_type[type_name] += int(tensor.n_bytes)
            tensors.append({
                "tensor_name": tensor.name,
                "shape": "x".join(str(dim) for dim in tensor.shape),
                "tensor_type": type_name,
                "parameter_count": int(tensor.n_elements),
                "storage_bytes": int(tensor.n_bytes),
            })
        stats = parameter_statistics(tensors, tie)
        storage = sum(int(t["storage_bytes"]) for t in tensors)
        file_bytes = path.stat().st_size
        vocab_field = reader.fields.get("tokenizer.ggml.tokens")
        vocab = len(vocab_field.contents()) if vocab_field is not None else None
        arch_field = reader.fields.get("general.architecture")
        arch_contents = arch_field.contents() if arch_field is not None else None
        record.update({
            "file_bytes": file_bytes, "tensor_count": len(tensors),
            "stored_elements": stats["stored_tensor_elements"],
            "logical_parameters": stats["logical_parameter_count"],
            "tensor_storage_bytes": storage,
            "effective_tensor_bpw": effective_storage_bpw(
                storage, stats["stored_tensor_elements"]),
            "embedding_bytes": next((t["storage_bytes"] for t in tensors
                                     if t["tensor_name"] == "token_embd.weight"), 0),
            "output_bytes": next((t["storage_bytes"] for t in tensors
                                  if t["tensor_name"] == "output.weight"), 0),
            "tensor_type_counts": json.dumps(dict(sorted(type_counts.items())),
                                             ensure_ascii=False),
            "tokenizer_vocab": vocab,
            "architecture": (arch_contents[0] if isinstance(arch_contents, list)
                             else arch_contents),
            "status": "ok",
        })
        if stats["logical_parameter_count"]:
            record["effective_file_bits_per_logical_parameter"] = (
                effective_file_bits_per_logical_parameter(
                    file_bytes, stats["logical_parameter_count"]))
        distribution = []
        for type_name in sorted(type_counts):
            distribution.append({
                "model_id": model["model_id"], "quantization": quantization,
                "tensor_type": type_name, "tensor_count": type_counts[type_name],
                "elements": elements_by_type[type_name],
                "storage_bytes": bytes_by_type[type_name],
                "byte_share": bytes_by_type[type_name] / storage if storage else 0.0,
            })
        record["_tensor_names"] = sorted(t["tensor_name"] for t in tensors)
        record["_structure"] = {
            key: value for key, value in (
                ("architecture", record.get("architecture")),
                ("tensor_names", record["_tensor_names"]),
                ("tokenizer_vocab", vocab),
            )
        }
        return record, distribution
    except Exception as exc:
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--allow-missing", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(Path(args.variants).read_text(encoding="utf-8"))

    storage_rows, dist_rows = [], []
    for model in config["models"]:
        tie = read_source_tie(model)
        structure_seen = {}
        records = []
        for quantization in model["target_quantizations"]:
            record, distribution = inspect_variant(model, quantization, tie)
            records.append(record)
            dist_rows.extend(distribution)
            structure_seen[quantization] = record.get("_structure")
        reference = next((r for r in records if r["quantization"] == "F16"
                          and r["status"] == "ok"), None)
        for record in records:
            if reference and record["status"] == "ok":
                record["compression_ratio_vs_f16"] = compression_ratio(
                    reference["file_bytes"], record["file_bytes"])
                record["storage_reduction_vs_f16"] = storage_reduction(
                    reference["file_bytes"], record["file_bytes"])
            record.pop("_structure", None)
            names = record.pop("_tensor_names", None)
            structure = structure_seen.get(record["quantization"])
            if reference and structure and record["status"] == "ok":
                base = structure_seen.get("F16")
                record["architecture_ok"] = (
                    structure.get("architecture") == base.get("architecture")
                    and structure.get("tensor_names") == base.get("tensor_names")
                    and structure.get("tokenizer_vocab") == base.get("tokenizer_vocab"))
            storage_rows.append({key: record.get(key) for key in STORAGE_FIELDS})

    storage_dir = ROOT / "results/p3/storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    with open(storage_dir / "model_storage.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=STORAGE_FIELDS)
        writer.writeheader()
        writer.writerows(storage_rows)
    with open(storage_dir / "tensor_type_distribution.csv", "w", newline="",
              encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=DIST_FIELDS)
        writer.writeheader()
        writer.writerows(dist_rows)

    missing = [r for r in storage_rows if r["status"] == "missing"]
    errors = [r for r in storage_rows if r["status"] == "error"]
    print(f"{len(storage_rows)} variants, {len(missing)} missing, {len(errors)} errors")
    for row in storage_rows:
        if row["status"] == "ok":
            print(f"  {row['model_id']} {row['quantization']}: "
                  f"{row['file_bytes']} B, {row['effective_tensor_bpw']:.4f} bpw")
    return 0 if (not errors and (args.allow_missing or not missing)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
