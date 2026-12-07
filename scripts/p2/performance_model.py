"""Theory model for Qwen3 prefill/decode on this CPU-GPU platform.

All formulas use real GGUF parameters. A multiply-add counts as 2 FLOPs.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def estimate_projection_flops(d: int, h: int, h_kv: int, d_k: int, d_v: int) -> dict:
    f_q = 2 * d * h * d_k
    f_k = 2 * d * h_kv * d_k
    f_v = 2 * d * h_kv * d_v
    f_o = 2 * h * d_v * d
    return {"q": f_q, "k": f_k, "v": f_v, "o": f_o,
            "total": f_q + f_k + f_v + f_o}


def estimate_ffn_flops(d: int, f: int) -> int:
    # gate and up: 2*d*f each; down: 2*f*d
    return 6 * d * f


def estimate_attention_flops_prefill(h: int, d_k: int, d_v: int, seq: int) -> float:
    # ideal causal positions: S*(S+1)/2 pairs, QK + AV
    return float(h * (d_k + d_v) * seq * (seq + 1))


def estimate_attention_flops_decode(h: int, d_k: int, d_v: int, context: int) -> float:
    # context includes the current token
    return float(2 * h * (d_k + d_v) * context)


def estimate_output_flops(d: int, vocab: int, n_logits: int = 1) -> int:
    return 2 * n_logits * d * vocab


def estimate_prefill_flops(p: dict, prompt_tokens: int, n_logits: int = 1) -> dict:
    proj = estimate_projection_flops(p["d"], p["h"], p["h_kv"], p["d_k"], p["d_v"])
    ffn = estimate_ffn_flops(p["d"], p["f"])
    attn = estimate_attention_flops_prefill(p["h"], p["d_k"], p["d_v"], prompt_tokens)
    per_layer = prompt_tokens * (proj["total"] + ffn) + attn
    output = estimate_output_flops(p["d"], p["vocab"], n_logits)
    return {"projection": prompt_tokens * proj["total"] * p["layers"],
            "ffn": prompt_tokens * ffn * p["layers"],
            "attention": attn * p["layers"],
            "output": output,
            "total": per_layer * p["layers"] + output}


def estimate_decode_flops(p: dict, context: int, n_logits: int = 1) -> dict:
    proj = estimate_projection_flops(p["d"], p["h"], p["h_kv"], p["d_k"], p["d_v"])
    ffn = estimate_ffn_flops(p["d"], p["f"])
    attn = estimate_attention_flops_decode(p["h"], p["d_k"], p["d_v"], context)
    per_layer = proj["total"] + ffn + attn
    output = estimate_output_flops(p["d"], p["vocab"], n_logits)
    return {"projection": proj["total"] * p["layers"],
            "ffn": ffn * p["layers"],
            "attention": attn * p["layers"],
            "output": output,
            "total": per_layer * p["layers"] + output}


def estimate_decode_sequence_flops(p: dict, context_start: int, n_gen: int) -> int:
    """Total decode FLOPs for n_gen steps with visible context D+1 ... D+n_gen.

    llama-bench starts generation at pos = max_position + 1 (llama-bench.cpp
    2179-2183), so the first generated token already sees the depth D context
    plus itself.
    """
    total = 0
    for step in range(1, n_gen + 1):
        total += estimate_decode_flops(p, context_start + step)["total"]
    return total


def decode_sequence_summary(p: dict, initial_depth: int, n_gen: int) -> dict:
    total = estimate_decode_sequence_flops(p, initial_depth, n_gen)
    mean = total / n_gen if n_gen else None
    return {
        "decode_sequence_total_flops": total,
        "decode_mean_flops_per_token": mean,
        "initial_context_depth": initial_depth,
        "final_context_depth": initial_depth + n_gen,
        "mean_visible_context": (initial_depth + (n_gen + 1) / 2.0
                                 if n_gen else None),
        "n_gen": n_gen,
    }


def estimate_kv_cache_bytes(p: dict, context: int,
                            bytes_per_k: float = 2.0, bytes_per_v: float = 2.0) -> int:
    per_token_per_layer = p["h_kv"] * (p["d_k"] * bytes_per_k + p["d_v"] * bytes_per_v)
    return int(p["layers"] * context * per_token_per_layer)


def tensor_storage_bytes(rows: list[dict]) -> int:
    """All tensor bytes stored in the GGUF file."""
    return sum(int(r["storage_bytes"]) for r in rows)


def tensor_weight_bytes(rows: list[dict]) -> int:
    """Decode-active weight bytes: every tensor except the token embedding table.

    token_embd is used for input lookup only and stays on the CPU in llama.cpp.
    This is not the total storage size of the model.
    """
    return sum(int(r["storage_bytes"]) for r in rows if r["tensor_name"] != "token_embd.weight")


def layer_weight_bytes(rows: list[dict]) -> dict:
    result = {}
    for row in rows:
        if row["layer_index"] not in ("", None):
            idx = int(row["layer_index"])
            result[idx] = result.get(idx, 0) + int(row["storage_bytes"])
    return result


def output_layer_bytes(rows: list[dict]) -> int:
    return sum(int(r["storage_bytes"]) for r in rows
               if r["tensor_name"] in ("output.weight", "output_norm.weight"))


def offload_allocation(requested_layers: int, total_layers: int) -> dict:
    """Layer placement used by llama_model_base::load_tensors.

    llama-model.cpp:1923-1948 (build b12855): i_gpu_start =
    max(L + 1 - ngl, 0), act_gpu_layers = min(ngl, L + 1); the output unit is
    layer index L, and the input embedding is always kept on the CPU
    (llama-model.cpp:1937-1939). A negative -ngl means all L + 1 units.
    """
    if requested_layers < 0:
        effective_request = total_layers + 1
    else:
        effective_request = requested_layers
    units = min(effective_request, total_layers + 1)
    gpu_start = max(total_layers + 1 - units, 0)
    transformer_on_gpu = max(0, min(total_layers, gpu_start + units) - gpu_start)
    output_on_gpu = units > 0
    return {
        "requested_gpu_layers": requested_layers,
        "transformer_layers_on_gpu": transformer_on_gpu,
        "output_layer_on_gpu": output_on_gpu,
        "input_embedding_on_gpu": False,
        "offloaded_units": transformer_on_gpu + (1 if output_on_gpu else 0),
        "gpu_start_layer": gpu_start,
        "max_offloadable_units": total_layers + 1,
    }


def offload_weight_fraction(rows: list[dict], requested_layers: int, total_layers: int) -> dict:
    """Estimated GPU placement of weights for -ngl.

    Storage and decode-active fractions use explicit, different denominators.
    The input embedding is never counted as GPU-resident.
    """
    alloc = offload_allocation(requested_layers, total_layers)
    per_layer = layer_weight_bytes(rows)
    output_bytes = output_layer_bytes(rows)
    gpu_bytes = sum(v for k, v in per_layer.items() if k >= alloc["gpu_start_layer"])
    if alloc["output_layer_on_gpu"]:
        gpu_bytes += output_bytes
    total_storage = tensor_storage_bytes(rows)
    decode_active = tensor_weight_bytes(rows)
    cpu_storage = total_storage - gpu_bytes
    cpu_active = decode_active - gpu_bytes
    return {
        **alloc,
        "gpu_weight_bytes": gpu_bytes,
        "cpu_weight_bytes": cpu_active,
        "total_tensor_storage_bytes": total_storage,
        "decode_active_weight_bytes": decode_active,
        "estimated_gpu_tensor_storage_bytes": gpu_bytes,
        "estimated_gpu_decode_active_weight_bytes": gpu_bytes,
        "estimated_gpu_storage_fraction":
            gpu_bytes / total_storage if total_storage else None,
        "estimated_gpu_decode_active_fraction":
            gpu_bytes / decode_active if decode_active else None,
        "cpu_tensor_storage_bytes": cpu_storage,
        "cpu_decode_active_weight_bytes": cpu_active,
        "output_layer_bytes": output_bytes,
        "assumption": ("theoretical tensor placement from llama.cpp source; "
                       "not a per-tensor observation of the loaded buffers"),
    }


def estimate_prefill_memory_bytes(p: dict, prompt_tokens: int,
                                  active_weight_bytes: int) -> dict:
    """Idealized prefill traffic: active weights once plus KV writes."""
    kv_write = estimate_kv_cache_bytes(p, prompt_tokens)
    total = active_weight_bytes + kv_write
    return {
        "weights": active_weight_bytes,
        "kv_write": kv_write,
        "total": total,
        "assumptions": ("weights read once for the whole prompt (ideal reuse); "
                        "KV for the prompt is written once; batch splitting, "
                        "activations, attention intermediates, dequantization "
                        "and cache effects are not modeled; not a DRAM counter"),
    }


def estimate_decode_memory_bytes(p: dict, initial_depth: int, n_gen: int,
                                 active_weight_bytes: int) -> dict:
    """Idealized decode traffic summed over the generated tokens."""
    kv_per_token = estimate_kv_cache_bytes(p, 1)
    kv_read = 0
    for step in range(1, n_gen + 1):
        kv_read += estimate_kv_cache_bytes(p, initial_depth + step)
    kv_write = n_gen * kv_per_token
    total = n_gen * active_weight_bytes + kv_read + kv_write
    return {
        "weights": n_gen * active_weight_bytes,
        "kv_read": kv_read,
        "kv_write": kv_write,
        "kv_capacity_at_final_depth": estimate_kv_cache_bytes(
            p, initial_depth + n_gen),
        "total": total,
        "mean_bytes_per_token": total / n_gen if n_gen else None,
        "assumptions": ("every generated token reads all active weights and "
                        "the full visible KV, and writes one KV token; Flash "
                        "Attention/cache reuse and activation traffic are not "
                        "modeled; not a DRAM counter"),
    }


def estimate_arithmetic_intensity(flops: float, bytes_: float) -> float | None:
    if bytes_ <= 0:
        return None
    return flops / bytes_


def estimate_roofline_bound(flops: float, bytes_: float,
                            compute_peak_flops: float | None,
                            bandwidth_bytes_s: float | None) -> dict:
    """Roofline-style reference times.

    The bandwidth value is an empirical microbenchmark reference, not a
    strict hardware lower or upper bound. With an unknown compute peak only
    the memory reference time is available.
    """
    compute_time = flops / compute_peak_flops if compute_peak_flops else None
    memory_time = bytes_ / bandwidth_bytes_s if bandwidth_bytes_s else None
    candidates = [t for t in (compute_time, memory_time) if t is not None]
    longer = max(candidates) if candidates else None
    return {"compute_time_s": compute_time,
            "memory_reference_time_s": memory_time,
            "longer_known_time_s": longer,
            "reference_throughput_per_s": (1.0 / longer) if longer else None,
            "note": ("not a hardware-bound proof; compute peak is null and "
                     "the bandwidth reference comes from a different access "
                     "pattern")}


def estimate_transfer_time(bytes_: float, bandwidth_bytes_s: float | None) -> float | None:
    if not bandwidth_bytes_s:
        return None
    return bytes_ / bandwidth_bytes_s


def model_params(metadata: dict) -> dict:
    return {
        "d": metadata["embedding_length"],
        "h": metadata["attention_head_count"],
        "h_kv": metadata["attention_head_count_kv"],
        "d_k": metadata["key_head_dimension"],
        "d_v": metadata["value_head_dimension"],
        "f": metadata["feed_forward_length"],
        "layers": metadata["block_count"],
        "vocab": metadata["vocabulary_size"],
    }


def load_inputs(root: Path):
    model_dir = root / "results/p2/model"
    summaries = json.loads((model_dir / "model_summary.json").read_text(encoding="utf-8"))
    inventory = {}
    with open(model_dir / "tensor_inventory.csv", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            inventory.setdefault(row["model_id"], []).append(row)
    hardware_path = root / "configs/p2/hardware_model.json"
    hardware = json.loads(hardware_path.read_text(encoding="utf-8")) if hardware_path.exists() else {}
    return summaries, inventory, hardware


def _workload_row(meta: dict, workload: str, initial_depth: int, n_gen: int,
                  final_depth: int, mean_context, flops: float,
                  weights_bytes: int, kv_bytes: int, total_bytes: int,
                  mean_bytes, mean_flops, assumptions: str,
                  kv_capacity: int) -> dict:
    return {
        "model_id": meta["model_id"],
        "workload": workload,
        "initial_context_depth": initial_depth,
        "n_gen": n_gen,
        "final_context_depth": final_depth,
        "mean_visible_context": mean_context,
        "estimated_workload_flops": flops,
        "estimated_memory_bytes": total_bytes,
        "estimated_memory_bytes_per_token": mean_bytes,
        "weights_bytes": weights_bytes,
        "kv_bytes": kv_bytes,
        "kv_capacity_bytes_at_final_depth": kv_capacity,
        "estimated_mean_flops_per_token": mean_flops,
        "estimated_arithmetic_intensity_flop_per_byte":
            estimate_arithmetic_intensity(flops, total_bytes),
        "memory_model_assumptions": assumptions,
    }


def write_theory(root: Path, contexts=(128, 512, 1024, 2048, 4096)) -> dict:
    summaries, inventory, hardware = load_inputs(root)
    out = root / "results/p2/theory"
    out.mkdir(parents=True, exist_ok=True)

    compute_rows, kv_rows, ai_rows, roof_rows, het_rows = [], [], [], [], []
    for meta in summaries:
        p = model_params(meta)
        rows = inventory[meta["model_id"]]
        active_bytes = tensor_weight_bytes(rows)
        storage_bytes = tensor_storage_bytes(rows)
        kv_per_token = estimate_kv_cache_bytes(p, 1)
        for ctx in contexts:
            pre = estimate_prefill_flops(p, ctx)
            dec = estimate_decode_flops(p, ctx)
            kv = estimate_kv_cache_bytes(p, ctx)
            pre_mem = estimate_prefill_memory_bytes(p, ctx, active_bytes)
            dec_bytes = active_bytes + kv + kv_per_token
            compute_rows.append({
                "model_id": meta["model_id"], "context": ctx,
                "stored_tensor_elements": meta.get("stored_tensor_elements"),
                "logical_parameter_count": meta.get("logical_parameter_count"),
                "prefill_prompt_tokens": ctx,
                "prefill_projection_flops": pre["projection"],
                "prefill_ffn_flops": pre["ffn"],
                "prefill_attention_flops": int(pre["attention"]),
                "prefill_output_flops": pre["output"],
                "prefill_total_flops": pre["total"],
                "prefill_estimated_bytes": pre_mem["total"],
                "decode_step_context": ctx,
                "decode_projection_flops": dec["projection"],
                "decode_ffn_flops": dec["ffn"],
                "decode_attention_flops": int(dec["attention"]),
                "decode_output_flops": dec["output"],
                "decode_total_flops": dec["total"],
                "decode_estimated_bytes_per_token": dec_bytes,
            })
            kv_rows.append({
                "model_id": meta["model_id"], "context": ctx,
                "layers": p["layers"], "kv_heads": p["h_kv"],
                "head_dim_k": p["d_k"], "head_dim_v": p["d_v"],
                "bytes_per_k_element": 2, "bytes_per_v_element": 2,
                "kv_bytes_per_token": kv_per_token,
                "theoretical_kv_bytes": kv,
                "theoretical_kv_mib": round(kv / 1024 ** 2, 3),
            })
            ai_rows.append(_workload_row(
                meta, f"PP{ctx}", 0, 0, ctx, None, pre["total"],
                pre_mem["weights"], pre_mem["kv_write"], pre_mem["total"],
                pre_mem["total"] / ctx, pre["total"] / ctx,
                pre_mem["assumptions"], kv))
            ai_rows.append(_workload_row(
                meta, f"TG1@C{ctx}", ctx - 1, 1, ctx, ctx, dec["total"],
                active_bytes, kv + kv_per_token, dec_bytes,
                dec_bytes, dec["total"],
                ("one decode step with visible context C; weights read once; "
                 "KV read for C tokens and one KV token written; Flash "
                 "Attention/cache reuse not modeled"),
                kv))

        for depth in (0, 512, 4096):
            seq = decode_sequence_summary(p, depth, 128)
            mem = estimate_decode_memory_bytes(p, depth, 128, active_bytes)
            ai_rows.append(_workload_row(
                meta, f"TG128@depth{depth}", depth, 128,
                seq["final_context_depth"], seq["mean_visible_context"],
                seq["decode_sequence_total_flops"], mem["weights"],
                mem["kv_read"] + mem["kv_write"], mem["total"],
                mem["mean_bytes_per_token"],
                seq["decode_mean_flops_per_token"], mem["assumptions"],
                mem["kv_capacity_at_final_depth"]))

        for row in ai_rows:
            if row["model_id"] != meta["model_id"]:
                continue
            roof_rows.append({
                "model_id": meta["model_id"],
                "workload": row["workload"],
                "flops": row["estimated_workload_flops"],
                "bytes": row["estimated_memory_bytes"],
                "arithmetic_intensity_flop_per_byte":
                    row["estimated_arithmetic_intensity_flop_per_byte"],
                "cpu_compute_peak_flops":
                    hardware.get("cpu", {}).get("compute_peak_flops"),
                "cpu_bandwidth_reference_bytes_s":
                    hardware.get("cpu", {}).get("measured_memory_bandwidth_bytes_s"),
                "gpu_compute_peak_flops":
                    hardware.get("gpu", {}).get("compute_peak_flops"),
                "gpu_bandwidth_reference_bytes_s":
                    hardware.get("gpu", {}).get("measured_memory_bandwidth_bytes_s"),
                "note": ("compute peaks are null; bandwidth values are empirical "
                         "microbenchmark references from a different access "
                         "pattern, not strict bounds"),
            })

        for ngl in (0, 1, 4, 8, 12, 16, 20, 24, 28, 29, 99):
            frac = offload_weight_fraction(rows, ngl, p["layers"])
            het_rows.append({
                "model_id": meta["model_id"],
                "requested_gpu_layers": ngl,
                "transformer_layers_on_gpu": frac["transformer_layers_on_gpu"],
                "output_layer_on_gpu": frac["output_layer_on_gpu"],
                "input_embedding_on_gpu": frac["input_embedding_on_gpu"],
                "offloaded_units": frac["offloaded_units"],
                "max_offloadable_units": frac["max_offloadable_units"],
                "gpu_start_layer": frac["gpu_start_layer"],
                "gpu_weight_bytes": frac["gpu_weight_bytes"],
                "cpu_weight_bytes": frac["cpu_weight_bytes"],
                "total_tensor_storage_bytes": storage_bytes,
                "decode_active_weight_bytes": active_bytes,
                "estimated_gpu_tensor_storage_bytes":
                    frac["estimated_gpu_tensor_storage_bytes"],
                "estimated_gpu_decode_active_weight_bytes":
                    frac["estimated_gpu_decode_active_weight_bytes"],
                "estimated_gpu_storage_fraction":
                    frac["estimated_gpu_storage_fraction"],
                "estimated_gpu_decode_active_fraction":
                    frac["estimated_gpu_decode_active_fraction"],
                "cpu_tensor_storage_bytes": frac["cpu_tensor_storage_bytes"],
                "cpu_decode_active_weight_bytes":
                    frac["cpu_decode_active_weight_bytes"],
                "output_layer_bytes": frac["output_layer_bytes"],
                "transfer_time_estimate_s": None,
                "assumption": frac["assumption"],
            })

    def write(name, fields, rows):
        with open(out / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    write("model_compute.csv", list(compute_rows[0].keys()), compute_rows)
    write("kv_cache_estimates.csv", list(kv_rows[0].keys()), kv_rows)
    write("arithmetic_intensity.csv", list(ai_rows[0].keys()), ai_rows)
    write("roofline_estimates.csv", list(roof_rows[0].keys()), roof_rows)
    write("heterogeneous_estimates.csv", list(het_rows[0].keys()), het_rows)
    return {"models": len(summaries), "contexts": len(contexts),
            "compute_rows": len(compute_rows)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(PROJECT_ROOT))
    args = parser.parse_args(argv)
    root = Path(args.project_root).resolve()
    summary = write_theory(root)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
