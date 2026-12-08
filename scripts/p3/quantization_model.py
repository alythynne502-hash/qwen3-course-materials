"""Storage and KV-cache arithmetic for P3.

Block layouts follow the local ggml definitions:
  QK8_0 = 32, block_q8_0 = 2-byte scale + 32 int8  -> 34 bytes / 32 elements
  QK4_0 = 32, block_q4_0 = 2-byte scale + 16 bytes -> 18 bytes / 32 elements
F16/F32/BF16 use 2/4/2 bytes per element. These are GGML storage sizes, not
vendor DRAM traffic.
"""
from __future__ import annotations

GGML_BLOCK_LAYOUT = {
    "f32": {"block": 1, "bytes": 4},
    "f16": {"block": 1, "bytes": 2},
    "bf16": {"block": 1, "bytes": 2},
    "f8_e4m3": {"block": 1, "bytes": 1},
    "q8_0": {"block": 32, "bytes": 34},
    "q4_0": {"block": 32, "bytes": 18},
    "q4_1": {"block": 32, "bytes": 20},
    "q5_0": {"block": 32, "bytes": 22},
    "q5_1": {"block": 32, "bytes": 24},
    "iq4_nl": {"block": 32, "bytes": 18},
}


def _positive(value: float, name: str) -> float:
    if value is None or value <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return float(value)


def effective_storage_bpw(tensor_storage_bytes: int, stored_elements: int) -> float:
    """8 * tensor bytes / stored GGUF elements (not nominal preset width)."""
    return 8.0 * _positive(tensor_storage_bytes, "tensor_storage_bytes") / \
        _positive(stored_elements, "stored_elements")


def effective_file_bits_per_logical_parameter(file_bytes: int,
                                              logical_parameters: int) -> float:
    """8 * whole file bytes / logical parameters (separate from tensor BPW)."""
    return 8.0 * _positive(file_bytes, "file_bytes") / \
        _positive(logical_parameters, "logical_parameters")


def compression_ratio(reference_bytes: int, quantized_bytes: int) -> float:
    return _positive(reference_bytes, "reference_bytes") / \
        _positive(quantized_bytes, "quantized_bytes")


def storage_reduction(reference_bytes: int, quantized_bytes: int) -> float:
    return 1.0 - _positive(quantized_bytes, "quantized_bytes") / \
        _positive(reference_bytes, "reference_bytes")


def type_bytes_per_element(type_name: str) -> float:
    key = type_name.lower()
    if key not in GGML_BLOCK_LAYOUT:
        raise ValueError(f"unsupported KV/weight type: {type_name}")
    layout = GGML_BLOCK_LAYOUT[key]
    return layout["bytes"] / layout["block"]


def type_block_layout(type_name: str) -> dict:
    key = type_name.lower()
    if key not in GGML_BLOCK_LAYOUT:
        raise ValueError(f"unsupported KV/weight type: {type_name}")
    return dict(GGML_BLOCK_LAYOUT[key])


def kv_bytes_per_token(model_metadata: dict, key_type: str, value_type: str) -> int:
    """Ideal per-token K+V storage without allocator or context padding."""
    layers = int(model_metadata["block_count"])
    kv_heads = int(model_metadata["attention_head_count_kv"])
    head_k = int(model_metadata["key_head_dimension"])
    head_v = int(model_metadata["value_head_dimension"])
    k_bytes = type_bytes_per_element(key_type) * head_k
    v_bytes = type_bytes_per_element(value_type) * head_v
    if k_bytes != int(k_bytes) or v_bytes != int(v_bytes):
        raise ValueError("head dimension is not a whole number of blocks")
    return int(layers * kv_heads * (k_bytes + v_bytes))


def estimate_kv_capacity(model_metadata: dict, context_length: int,
                         key_type: str, value_type: str,
                         padding_tokens: int = 0) -> dict:
    """Ideal capacity for a requested context; actual allocation is logged."""
    if context_length <= 0:
        raise ValueError("context_length must be positive")
    per_token = kv_bytes_per_token(model_metadata, key_type, value_type)
    cells = context_length + padding_tokens
    total = per_token * cells
    return {
        "context_length": context_length,
        "padding_tokens": padding_tokens,
        "cells": cells,
        "bytes_per_token": per_token,
        "kib_per_token": per_token / 1024.0,
        "total_bytes": total,
        "total_mib": total / (1024.0 * 1024.0),
        "key_type": key_type,
        "value_type": value_type,
        "definition": "layers * kv_heads * (head_dim_k*bpe_k + head_dim_v*bpe_v) * cells",
    }


def compare_kv_capacity(theoretical_bytes: int, actual_bytes: int) -> dict:
    if actual_bytes is None:
        return {"actual_bytes": None, "relative_error": None,
                "note": "actual KV buffer not observed"}
    error = (actual_bytes - theoretical_bytes) / theoretical_bytes
    return {
        "actual_bytes": actual_bytes,
        "difference_bytes": actual_bytes - theoretical_bytes,
        "relative_error": error,
        "note": "actual includes allocator/context padding and per-layer buffer rounding",
    }
