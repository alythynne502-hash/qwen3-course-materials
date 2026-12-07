"""Read real GGUF metadata and tensor inventory without loading model weights."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LLAMA_ROOT = PROJECT_ROOT.parent / "llama.cpp"
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))

import gguf  # noqa: E402

FIELDS = {
    "architecture": "general.architecture",
    "model_name": "general.name",
    "file_type": "general.file_type",
    "block_count": "qwen3.block_count",
    "embedding_length": "qwen3.embedding_length",
    "feed_forward_length": "qwen3.feed_forward_length",
    "attention_head_count": "qwen3.attention.head_count",
    "attention_head_count_kv": "qwen3.attention.head_count_kv",
    "key_head_dimension": "qwen3.attention.key_length",
    "value_head_dimension": "qwen3.attention.value_length",
    "context_length": "qwen3.context_length",
}


def _contents(reader, key):
    field = reader.fields.get(key)
    if field is None:
        return None
    values = field.contents()
    if isinstance(values, list) and len(values) == 1:
        return values[0]
    return values


def layer_index(name: str) -> int | None:
    if name.startswith("blk."):
        try:
            return int(name.split(".")[1])
        except (IndexError, ValueError):
            return None
    return None


def inspect_model(model: dict) -> tuple[dict, list[dict]]:
    path = PROJECT_ROOT.parent / model["local_dir"] / model["filename"]
    with open(path, "rb") as handle:
        magic = handle.read(4)
    reader = gguf.GGUFReader(str(path))

    params = {key: _contents(reader, gguf_key) for key, gguf_key in FIELDS.items()}
    vocab_field = reader.fields.get("tokenizer.ggml.tokens")
    vocab_size = len(vocab_field.contents()) if vocab_field is not None else None

    tensors = []
    type_counter = Counter()
    for tensor in reader.tensors:
        type_name = gguf.GGMLQuantizationType(tensor.tensor_type).name
        type_counter[type_name] += 1
        tensors.append({
            "model_id": model["model_id"],
            "tensor_name": tensor.name,
            "shape": "x".join(str(dim) for dim in tensor.shape),
            "tensor_type": type_name,
            "parameter_count": int(tensor.n_elements),
            "storage_bytes": int(tensor.n_bytes),
            "layer_index": layer_index(tensor.name),
        })

    metadata = {
        "model_id": model["model_id"],
        "revision": model.get("revision"),
        "local_path": str(path),
        "file_size_bytes": path.stat().st_size,
        "gguf_magic": magic.hex(),
        "gguf_tensor_count": len(tensors),
        "parameter_count": sum(t["parameter_count"] for t in tensors),
        "tensor_storage_bytes": sum(t["storage_bytes"] for t in tensors),
        "has_output_weight": any(t["tensor_name"] == "output.weight" for t in tensors),
        "tensor_type_counts": dict(sorted(type_counter.items())),
        "vocabulary_size": vocab_size,
        **params,
    }
    return metadata, tensors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(PROJECT_ROOT))
    args = parser.parse_args(argv)
    root = Path(args.project_root).resolve()
    config = json.loads((root / "configs/p1/models.json").read_text(encoding="utf-8"))
    out_dir = root / "results/p2/model"
    out_dir.mkdir(parents=True, exist_ok=True)

    all_tensors = []
    summaries = []
    for model in config["models"]:
        metadata, tensors = inspect_model(model)
        m = metadata["model_id"].replace("qwen3-", "qwen3_").replace(".", "_")
        (out_dir / f"{m}_metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        all_tensors.extend(tensors)
        summaries.append(metadata)
        print(f"{metadata['model_id']}: tensors={metadata['gguf_tensor_count']} "
              f"params={metadata['parameter_count']} bytes={metadata['tensor_storage_bytes']}")

    with open(out_dir / "tensor_inventory.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "model_id", "tensor_name", "shape", "tensor_type",
            "parameter_count", "storage_bytes", "layer_index"])
        writer.writeheader()
        writer.writerows(all_tensors)

    (out_dir / "model_summary.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
