"""Read real GGUF metadata and tensor inventory without loading model weights."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from env_paths import get_llama_dir, get_models_dir, get_workspace_root  # noqa: E402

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


def nominal_parameter_scale(model_id: str) -> str | None:
    match = re.search(r"(\d+(?:\.\d+)?)b$", model_id.lower())
    return f"{match.group(1).upper()}B" if match else None


def _tensor_by_name(tensors: list[dict], name: str) -> dict | None:
    return next((t for t in tensors if t["tensor_name"] == name), None)


def parameter_statistics(tensors: list[dict],
                         tie_word_embeddings: bool | None) -> dict:
    """Separate GGUF stored elements from the source model logical parameters."""
    stored = sum(int(t["parameter_count"]) for t in tensors)
    embedding = _tensor_by_name(tensors, "token_embd.weight")
    output = _tensor_by_name(tensors, "output.weight")
    embedding_elements = int(embedding["parameter_count"]) if embedding else 0
    output_elements = int(output["parameter_count"]) if output else 0

    if tie_word_embeddings is None:
        logical = None
        basis = ("tie_word_embeddings is unknown; logical parameter count not "
                 "reported")
    elif output is None:
        if tie_word_embeddings:
            logical = stored
            basis = ("source config ties embeddings; GGUF stores one embedding "
                     "matrix and no separate output tensor")
        else:
            logical = stored + embedding_elements
            basis = ("source config does not tie embeddings; GGUF has no "
                     "output tensor, so one vocabulary projection matching "
                     "token_embd shape is added to the stored elements")
    elif tie_word_embeddings:
        logical = stored - output_elements
        basis = ("source config ties embeddings; GGUF stores token_embd and "
                 "output separately (possibly with different quantization), "
                 "so the shared vocabulary projection is counted once by "
                 "subtracting output_tensor_elements; this does not imply the "
                 "two quantized matrices share physical storage")
    else:
        logical = stored
        basis = ("source config does not tie embeddings; token_embd and "
                 "output are distinct parameters")

    return {
        "stored_tensor_elements": stored,
        "embedding_tensor_elements": embedding_elements,
        "output_tensor_elements": output_elements,
        "logical_parameter_count": logical,
        "logical_parameter_count_basis": basis,
    }


def load_source_config(model: dict) -> dict:
    """Load the small upstream config.json used to verify architecture facts."""
    base = (model.get("base_model") or "").rsplit("/", 1)[-1]
    path = PROJECT_ROOT / "results/p2/model/source" / f"{base}_config.json"
    provenance_path = PROJECT_ROOT / "results/p2/model/source/sources.json"
    if not path.exists():
        return {"config": None, "path": str(path), "provenance": None,
                "reason": "source config.json not present"}
    provenance = None
    if provenance_path.exists():
        data = json.loads(provenance_path.read_text(encoding="utf-8"))
        provenance = data.get("files", {}).get(base)
    return {"config": json.loads(path.read_text(encoding="utf-8")),
            "path": str(path), "provenance": provenance, "reason": None}


def validate_source_config(config: dict, params: dict,
                           vocabulary_size: int | None) -> str | None:
    """Return None if the source config matches GGUF architecture, else a reason."""
    checks = {
        "hidden_size": params.get("embedding_length"),
        "vocab_size": vocabulary_size,
        "num_hidden_layers": params.get("block_count"),
        "num_attention_heads": params.get("attention_head_count"),
        "num_key_value_heads": params.get("attention_head_count_kv"),
        "intermediate_size": params.get("feed_forward_length"),
    }
    mismatches = [f"{key}={config.get(key)} vs GGUF {value}"
                  for key, value in checks.items()
                  if config.get(key) != value]
    return None if not mismatches else "; ".join(mismatches)


def model_file(model: dict) -> Path:
    local_dir = Path(model["local_dir"])
    if local_dir.is_relative_to("models"):
        return get_models_dir() / local_dir.relative_to("models") / model["filename"]
    return get_workspace_root() / local_dir / model["filename"]


def inspect_model(model: dict) -> tuple[dict, list[dict]]:
    path = model_file(model)
    with open(path, "rb") as handle:
        magic = handle.read(4)

    gguf_dir = get_llama_dir() / "gguf-py"
    if gguf_dir.is_dir() and str(gguf_dir) not in sys.path:
        sys.path.insert(0, str(gguf_dir))
    try:
        import gguf
    except ModuleNotFoundError as error:
        if error.name != "gguf":
            raise
        raise ModuleNotFoundError(
            "GGUF inspection requires llama.cpp/gguf-py. Set LLAMA_CPP_DIR to its source checkout."
        ) from error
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

    source = load_source_config(model)
    tie = None
    source_reason = source["reason"]
    validation = None
    if source["config"] is not None:
        validation = validate_source_config(source["config"], params, vocab_size)
        if validation is None:
            tie = source["config"].get("tie_word_embeddings")
            if not isinstance(tie, bool):
                tie = None
                source_reason = "source config has no boolean tie_word_embeddings"
        else:
            source_reason = f"source config does not match GGUF: {validation}"

    stats = parameter_statistics(tensors, tie)
    output_tensor = _tensor_by_name(tensors, "output.weight")
    embedding_tensor = _tensor_by_name(tensors, "token_embd.weight")
    provenance = source["provenance"] or {}

    metadata = {
        "model_id": model["model_id"],
        "revision": model.get("revision"),
        "local_path": str(path),
        "file_size_bytes": path.stat().st_size,
        "gguf_magic": magic.hex(),
        "gguf_tensor_count": len(tensors),
        # compatibility name; equals stored_tensor_elements, not the logical
        # parameter count of the source model
        "parameter_count": stats["stored_tensor_elements"],
        "stored_tensor_elements": stats["stored_tensor_elements"],
        "tensor_storage_bytes": sum(t["storage_bytes"] for t in tensors),
        "embedding_tensor_elements": stats["embedding_tensor_elements"],
        "output_tensor_elements": stats["output_tensor_elements"],
        "embedding_tensor_bytes": (int(embedding_tensor["storage_bytes"])
                                   if embedding_tensor else 0),
        "output_tensor_bytes": (int(output_tensor["storage_bytes"])
                                if output_tensor else 0),
        "nominal_parameter_scale": nominal_parameter_scale(model["model_id"]),
        "logical_parameter_count": stats["logical_parameter_count"],
        "tie_word_embeddings": tie,
        "tie_word_embeddings_source": provenance.get("source_url"),
        "tie_word_embeddings_revision": provenance.get("revision"),
        "logical_parameter_count_basis": stats["logical_parameter_count_basis"],
        "source_config_path": source["path"],
        "source_config_reason": source_reason,
        "has_output_weight": output_tensor is not None,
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
              f"stored_elements={metadata['stored_tensor_elements']} "
              f"logical_params={metadata['logical_parameter_count']} "
              f"bytes={metadata['tensor_storage_bytes']}")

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
