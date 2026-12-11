"""Supplementary diagnostic: KV quantization at np1, l4096, CPU.

Not part of the paired P5-D inference. Runs each KV type twice with the
same prompt so the np4 slowdown can be separated from concurrency effects.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from server_runner import (P5, ROOT, execute_window, load_config,
                           token_cache_path)

OUT = P5 / "generalization" / "kv_diag"
RAW = OUT / "raw"
LOGS = P5 / "logs" / "generalization"

FIELDS = ["scenario_id", "repeat", "kv_type_k", "kv_type_v", "parallel",
          "input_length", "aggregate_output_throughput", "mean_ttft_ms",
          "mean_tpot_ms", "mean_e2e_ms", "server_prompt_ms",
          "server_predicted_ms", "wall_s", "error"]


def cond(kv_k, kv_v, sid):
    return {
        "scenario_id": sid, "backend": "cpu", "model": "qwen3-1.7b-q4_k_m",
        "quantization": "Q4_K_M", "kv_type_k": kv_k, "kv_type_v": kv_v,
        "flash_attn": "on", "threads": 8, "threads_batch": 16,
        "n_batch": 2048, "n_ubatch": 512, "np": 1, "length": 4096,
        "gen": 128, "ngl": 0, "ctx": 16384, "prompt_seed": 4242,
    }


def main():
    cfg = load_config()
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    RAW.mkdir(parents=True, exist_ok=True)
    cache = token_cache_path("qwen3-1.7b-q4_k_m")
    base_ids = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else None
    plan = [
        ("f16", "f16"), ("q8_0", "q8_0"), ("q8_0", "q4_0"),
        ("q8_0", "q4_0"), ("q8_0", "q8_0"), ("f16", "f16"),
    ]
    out = OUT / "window_metrics.csv"
    new = not out.exists()
    f = open(out, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(f, fieldnames=FIELDS)
    if new:
        w.writeheader()
        f.flush()
    port = [19950]
    for i, (kk, vv) in enumerate(plan):
        port[0] += 1
        sid = f"kvdiag_np1_l4096_{kk}_{vv}"
        rec = execute_window(cond(kk, vv, sid), "opt", 0, cfg, RAW, LOGS,
                             port[0], base_ids, work["base_text"])
        reqs = rec.get("requests") or []
        r0 = reqs[0] if reqs else {}
        w.writerow({
            "scenario_id": sid, "repeat": i // 2, "kv_type_k": kk,
            "kv_type_v": vv, "parallel": 1, "input_length": 4096,
            "aggregate_output_throughput": rec.get("aggregate_output_throughput"),
            "mean_ttft_ms": rec.get("mean_ttft_ms"),
            "mean_tpot_ms": rec.get("mean_tpot_ms"),
            "mean_e2e_ms": rec.get("mean_e2e_ms"),
            "server_prompt_ms": r0.get("server_prompt_ms"),
            "server_predicted_ms": r0.get("server_predicted_ms"),
            "wall_s": rec.get("wall_s"), "error": rec.get("error"),
        })
        f.flush()
        print(f"{sid} tps={rec.get('aggregate_output_throughput')} "
              f"tpot={rec.get('mean_tpot_ms')} err={rec.get('error')}",
              flush=True)
    f.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
