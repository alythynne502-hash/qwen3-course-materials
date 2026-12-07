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
    total = 0
    for step in range(1, n_gen + 1):
        total += estimate_decode_flops(p, context_start + step)["total"]
    return total


def estimate_kv_cache_bytes(p: dict, context: int,
                            bytes_per_k: float = 2.0, bytes_per_v: float = 2.0) -> int:
    per_token_per_layer = p["h_kv"] * (p["d_k"] * bytes_per_k + p["d_v"] * bytes_per_v)
    return int(p["layers"] * context * per_token_per_layer)


def tensor_weight_bytes(rows: list[dict]) -> int:
    """Weight bytes read per decode step: all tensors except the token embedding table."""
    return sum(int(r["storage_bytes"]) for r in rows if r["tensor_name"] != "token_embd.weight")


def layer_weight_bytes(rows: list[dict]) -> dict:
    result = {}
    for row in rows:
        if row["layer_index"] not in ("", None):
            idx = int(row["layer_index"])
            result[idx] = result.get(idx, 0) + int(row["storage_bytes"])
    return result


def offload_weight_fraction(rows: list[dict], requested_layers: int, total_layers: int) -> dict:
    """Weight fraction for -ngl following llama-model.cpp:1923-1948.

    Offload units are repeating layers plus the output layer; the window is the
    last units of [0, total_layers] where total_layers is the output layer.
    """
    units = min(requested_layers, total_layers + 1)
    gpu_start = max(total_layers + 1 - units, 0)
    per_layer = layer_weight_bytes(rows)
    output_bytes = sum(int(r["storage_bytes"]) for r in rows
                       if r["tensor_name"] in ("output.weight", "output_norm.weight"))
    gpu_bytes = sum(v for k, v in per_layer.items() if k >= gpu_start)
    if units > 0:
        gpu_bytes += output_bytes
    total = tensor_weight_bytes(rows)
    return {"offload_units": units, "gpu_start_layer": gpu_start,
            "gpu_weight_bytes": gpu_bytes, "cpu_weight_bytes": total - gpu_bytes,
            "gpu_weight_fraction": gpu_bytes / total if total else None,
            "output_layer_bytes": output_bytes}


def estimate_arithmetic_intensity(flops: float, bytes_: float) -> float | None:
    if bytes_ <= 0:
        return None
    return flops / bytes_


def estimate_roofline_bound(flops: float, bytes_: float,
                            compute_peak_flops: float | None,
                            bandwidth_bytes_s: float | None) -> dict:
    compute_time = flops / compute_peak_flops if compute_peak_flops else None
    memory_time = bytes_ / bandwidth_bytes_s if bandwidth_bytes_s else None
    candidates = [t for t in (compute_time, memory_time) if t is not None]
    lower = max(candidates) if candidates else None
    return {"compute_time_s": compute_time, "memory_time_s": memory_time,
            "lower_bound_s": lower,
            "upper_throughput": (1.0 / lower) if lower else None}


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


def write_theory(root: Path, contexts=(128, 512, 1024, 2048, 4096)) -> dict:
    summaries, inventory, hardware = load_inputs(root)
    out = root / "results/p2/theory"
    out.mkdir(parents=True, exist_ok=True)

    compute_rows, kv_rows, ai_rows, roof_rows, het_rows = [], [], [], [], []
    for meta in summaries:
        p = model_params(meta)
        rows = inventory[meta["model_id"]]
        weight_bytes = tensor_weight_bytes(rows)
        for ctx in contexts:
            pre = estimate_prefill_flops(p, ctx)
            dec = estimate_decode_flops(p, ctx)
            kv = estimate_kv_cache_bytes(p, ctx)
            dec_bytes = weight_bytes + kv
            pre_bytes = weight_bytes + kv
            ai_pre = estimate_arithmetic_intensity(pre["total"], pre_bytes)
            ai_dec = estimate_arithmetic_intensity(dec["total"], dec_bytes)
            compute_rows.append({
                "model_id": meta["model_id"], "context": ctx,
                "prefill_projection_flops": pre["projection"],
                "prefill_ffn_flops": pre["ffn"],
                "prefill_attention_flops": int(pre["attention"]),
                "prefill_output_flops": pre["output"],
                "prefill_total_flops": pre["total"],
                "decode_projection_flops": dec["projection"],
                "decode_ffn_flops": dec["ffn"],
                "decode_attention_flops": int(dec["attention"]),
                "decode_output_flops": dec["output"],
                "decode_total_flops": dec["total"],
            })
            kv_rows.append({
                "model_id": meta["model_id"], "context": ctx,
                "layers": p["layers"], "kv_heads": p["h_kv"],
                "head_dim_k": p["d_k"], "head_dim_v": p["d_v"],
                "bytes_per_k_element": 2, "bytes_per_v_element": 2,
                "theoretical_kv_bytes": kv,
                "theoretical_kv_mib": round(kv / 1024 ** 2, 3),
            })
            ai_rows.append({
                "model_id": meta["model_id"], "context": ctx,
                "prefill_flops": pre["total"],
                "prefill_bytes_assumed": pre_bytes,
                "prefill_arithmetic_intensity_flop_per_byte": ai_pre,
                "decode_flops": dec["total"],
                "decode_bytes_assumed": dec_bytes,
                "decode_arithmetic_intensity_flop_per_byte": ai_dec,
                "bytes_definition": "weight storage bytes (excluding token_embd) + theoretical KV bytes at context",
            })
            for mode, flops, bytes_ in (("prefill", pre["total"], pre_bytes),
                                         ("decode", dec["total"], dec_bytes)):
                roof_rows.append({
                    "model_id": meta["model_id"], "context": ctx, "mode": mode,
                    "flops": flops, "bytes": bytes_,
                    "cpu_compute_peak_flops": hardware.get("cpu", {}).get("compute_peak_flops"),
                    "cpu_bandwidth_bytes_s": hardware.get("cpu", {}).get("measured_memory_bandwidth_bytes_s"),
                    "gpu_compute_peak_flops": hardware.get("gpu", {}).get("compute_peak_flops"),
                    "gpu_bandwidth_bytes_s": hardware.get("gpu", {}).get("measured_memory_bandwidth_bytes_s"),
                    "note": "null peak keeps the bound parameterized; no value is fabricated",
                })
        for ngl in (0, 4, 8, 12, 16, 20, 24, 28, 29):
            frac = offload_weight_fraction(rows, ngl, p["layers"])
            het_rows.append({
                "model_id": meta["model_id"], "requested_gpu_layers": ngl,
                "offload_units": frac["offload_units"],
                "gpu_start_layer": frac["gpu_start_layer"],
                "gpu_weight_bytes": frac["gpu_weight_bytes"],
                "cpu_weight_bytes": frac["cpu_weight_bytes"],
                "gpu_weight_fraction": frac["gpu_weight_fraction"],
                "total_weight_bytes": weight_bytes,
                "output_layer_bytes": frac["output_layer_bytes"],
                "transfer_time_estimate_s": None,
                "assumption": "serial CPU+GPU estimate; activation transfer bytes not traced in P2",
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
