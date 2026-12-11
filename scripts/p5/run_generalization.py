"""P5-D generalization and sensitivity experiments (D1-D5).

Representative controlled conditions rather than a full factorial design.
D3 F16 control and D4 ngl0/ngl99 reuse the matching P5-B windows when every
relevant parameter matches; otherwise they are measured.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from server_runner import P5, ROOT, load_config, run_condition
from run_main_experiment import CsvSink

GEN = P5 / "generalization"
LOGS = P5 / "logs" / "generalization"
MAIN_CSV = P5 / "main" / "window_metrics.csv"

FIELDS = ["window_id", "group", "condition_id", "pair_id", "implementation",
          "backend", "model", "quantization", "kv_type_k", "kv_type_v",
          "ngl", "input_length", "parallel", "threads", "threads_batch",
          "ctx_total", "flash_attn", "aggregate_output_throughput",
          "mean_ttft_ms", "mean_tpot_ms", "mean_e2e_ms", "valid_requests",
          "total_requests", "peak_vram_mib", "source", "server_log", "error"]

MATCH = ["model", "quantization", "kv_type_k", "kv_type_v", "input_length",
         "parallel", "n_threads", "n_threads_batch", "ctx_total", "ngl",
         "flash_attn"]


def cond(gid, group, backend, model, quant, np_, length, ctx, ngl,
         kv_k="f16", kv_v="f16", seed=0, source="measured"):
    return {
        "scenario_id": gid, "group": group, "backend": backend,
        "model": model, "quantization": quant, "kv_type_k": kv_k,
        "kv_type_v": kv_v, "flash_attn": "on", "threads": 8,
        "threads_batch": 16, "n_batch": 2048, "n_ubatch": 512,
        "np": np_, "length": length, "gen": 128, "ngl": ngl, "ctx": ctx,
        "prompt_seed": 17 * len(gid) + seed, "reuse_scenario": source,
    }


def build_groups(cfg):
    m17 = "qwen3-1.7b-q4_k_m"
    c = cfg["context_policy"]
    groups = {}
    groups["model"] = [
        cond("d1_0.6b_q4_cpu_np1", "model", "cpu", "qwen3-0.6b-q4_k_m",
             "Q4_K_M", 1, 512, c["default_total"], 0, seed=1),
        cond("d1_0.6b_q4_cpu_np4", "model", "cpu", "qwen3-0.6b-q4_k_m",
             "Q4_K_M", 4, 512, c["default_total"], 0, seed=2),
        cond("d1_0.6b_q4_cuda_np4", "model", "cuda", "qwen3-0.6b-q4_k_m",
             "Q4_K_M", 4, 512, c["default_total"], 99, seed=3),
    ]
    groups["quantization"] = [
        cond("d2_1.7b_q8_cpu_np4", "quantization", "cpu", "qwen3-1.7b-q8_0",
             "Q8_0", 4, 512, c["default_total"], 0, seed=4),
        cond("d2_1.7b_q5km_cpu_np4", "quantization", "cpu", "qwen3-1.7b-q5_k_m",
             "Q5_K_M", 4, 512, c["default_total"], 0, seed=5),
        cond("d2_1.7b_q3km_cpu_np4", "quantization", "cpu", "qwen3-1.7b-q3_k_m",
             "Q3_K_M", 4, 512, c["default_total"], 0, seed=6),
    ]
    groups["kv"] = [
        cond("d3_1.7b_q4_cpu_np4_kv_f16", "kv", "cpu", m17, "Q4_K_M", 4,
             4096, c["l4096_np4_total"], 0, seed=7,
             source="cpu_l4096_np4"),
        cond("d3_1.7b_q4_cpu_np4_kv_q8", "kv", "cpu", m17, "Q4_K_M", 4,
             4096, c["l4096_np4_total"], 0, kv_k="q8_0", kv_v="q8_0", seed=8),
        cond("d3_1.7b_q4_cpu_np4_kv_q8_q4", "kv", "cpu", m17, "Q4_K_M", 4,
             4096, c["l4096_np4_total"], 0, kv_k="q8_0", kv_v="q4_0", seed=9),
    ]
    groups["offload"] = [
        cond("d4_1.7b_q4_cpu_np4_ngl0", "offload", "cpu", m17, "Q4_K_M", 4,
             512, c["default_total"], 0, seed=10, source="cpu_l512_np4"),
        cond("d4_1.7b_q4_cuda_np4_ngl8", "offload", "cuda", m17, "Q4_K_M", 4,
             512, c["default_total"], 8, seed=11),
        cond("d4_1.7b_q4_cuda_np4_ngl16", "offload", "cuda", m17, "Q4_K_M", 4,
             512, c["default_total"], 16, seed=12),
        cond("d4_1.7b_q4_cuda_np4_ngl99", "offload", "cuda", m17, "Q4_K_M", 4,
             512, c["default_total"], 99, seed=13, source="cuda_l512_np4"),
    ]
    groups["context"] = [
        cond("d5_1.7b_q4_cpu_np2_l8192", "context", "cpu", m17, "Q4_K_M", 2,
             8192, c["l8192_np2_total"], 0, seed=14),
        cond("d5_1.7b_q4_cuda_np2_l8192", "context", "cuda", m17, "Q4_K_M", 2,
             8192, c["l8192_np2_total"], 99, seed=15),
    ]
    return groups


def load_reuse(cond_, start, count):
    """Return matching P5-B window rows for a condition marked for reuse."""
    if not cond_.get("reuse_scenario") or cond_["reuse_scenario"] == "measured":
        return []
    if not MAIN_CSV.exists():
        return []
    rows = list(csv.DictReader(open(MAIN_CSV, encoding="utf-8")))
    sel = [r for r in rows if r["scenario_id"] == cond_["reuse_scenario"]]
    want = {
        "model": cond_["model"], "quantization": cond_["quantization"],
        "kv_type_k": cond_["kv_type_k"], "kv_type_v": cond_["kv_type_v"],
        "input_length": cond_["length"], "parallel": cond_["np"],
        "n_threads": cond_["threads"], "n_threads_batch": cond_["threads_batch"],
        "ctx_total": cond_["ctx"], "ngl": cond_["ngl"],
        "flash_attn": cond_["flash_attn"],
    }
    ok = [r for r in sel if all(str(r.get(k)) == str(v) for k, v in want.items())]
    per_side = {}
    for r in ok:
        per_side.setdefault(r["implementation"], []).append(r)
    sel_rows = []
    for s in ("orig", "opt"):
        rows_s = sorted(per_side.get(s, []),
                        key=lambda r: int(r["pair_id"]))
        rows_s = [r for r in rows_s if start <= int(r["pair_id"]) < start + count]
        if len(rows_s) < count:
            return []
        sel_rows += rows_s
    return sel_rows


def reuse_to_rows(cond_, rows):
    out = []
    for r in rows:
        out.append({
            "window_id": f"{cond_['scenario_id']}_{r['implementation']}_p{r['pair_id']}_reused",
            "group": cond_["group"], "condition_id": cond_["scenario_id"],
            "pair_id": r["pair_id"], "implementation": r["implementation"],
            "backend": r["backend"], "model": r["model"],
            "quantization": r["quantization"], "kv_type_k": r["kv_type_k"],
            "kv_type_v": r["kv_type_v"], "ngl": r["ngl"],
            "input_length": r["input_length"], "parallel": r["parallel"],
            "threads": r["n_threads"], "threads_batch": r["n_threads_batch"],
            "ctx_total": r["ctx_total"], "flash_attn": r["flash_attn"],
            "aggregate_output_throughput": float(r["aggregate_output_throughput"])
            if r["aggregate_output_throughput"] else None,
            "mean_ttft_ms": float(r["mean_ttft_ms"]) if r["mean_ttft_ms"] else None,
            "mean_tpot_ms": float(r["mean_tpot_ms"]) if r["mean_tpot_ms"] else None,
            "mean_e2e_ms": float(r["mean_e2e_ms"]) if r["mean_e2e_ms"] else None,
            "valid_requests": r["valid_requests"],
            "total_requests": r["total_requests"],
            "peak_vram_mib": r["peak_vram_mib"],
            "source": "reused_p5b", "server_log": r["server_log"],
            "error": r["error"],
        })
    return out


def measured_row(cond_, rec):
    return {
        "window_id": f"{cond_['scenario_id']}_{rec['side']}_p{rec['pair_id']}",
        "group": cond_["group"], "condition_id": cond_["scenario_id"],
        "pair_id": rec["pair_id"], "implementation": rec["side"],
        "backend": cond_["backend"], "model": cond_["model"],
        "quantization": cond_["quantization"],
        "kv_type_k": cond_["kv_type_k"], "kv_type_v": cond_["kv_type_v"],
        "ngl": cond_["ngl"], "input_length": cond_["length"],
        "parallel": cond_["np"], "threads": cond_["threads"],
        "threads_batch": cond_["threads_batch"], "ctx_total": cond_["ctx"],
        "flash_attn": cond_["flash_attn"],
        "aggregate_output_throughput": rec.get("aggregate_output_throughput"),
        "mean_ttft_ms": rec.get("mean_ttft_ms"),
        "mean_tpot_ms": rec.get("mean_tpot_ms"),
        "mean_e2e_ms": rec.get("mean_e2e_ms"),
        "valid_requests": rec.get("valid_requests"),
        "total_requests": rec.get("total_requests"),
        "peak_vram_mib": (rec.get("resource") or {}).get("gpu_mem_max_mib"),
        "source": "measured", "server_log": rec.get("server_log"),
        "error": rec.get("error"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=3)
    ap.add_argument("--pair-start", type=int, default=0)
    ap.add_argument("--pair-count", type=int, default=None)
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--only", default=None)
    ap.add_argument("--port-base", type=int, default=19800)
    args = ap.parse_args(argv)
    cfg = load_config()
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    groups = build_groups(cfg)
    if args.only:
        keys = [k.strip() for k in args.only.split(",")]
        groups = {k: v for k, v in groups.items() if k in keys}
    GEN.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    start = args.pair_start
    count = args.pair_count if args.pair_count is not None else args.pairs
    sinks = {}
    counts = {}
    port = [args.port_base]

    def port_alloc():
        port[0] += 1
        return port[0]

    for gname, conds in groups.items():
        gdir = GEN / gname
        (gdir / "raw").mkdir(parents=True, exist_ok=True)
        seen = set()
        wm_path = gdir / "window_metrics.csv"
        if args.skip_existing and wm_path.exists():
            seen = {r["window_id"] for r in
                    csv.DictReader(open(wm_path, encoding="utf-8"))}
        sink = CsvSink(wm_path, FIELDS)
        req_sink = CsvSink(gdir / "request_metrics.csv",
                           ["condition_id", "pair_id", "implementation", "queue",
                            "prompt_tokens", "generated_tokens", "ttft_ms",
                            "tpot_ms", "e2e_ms", "server_prompt_ms",
                            "server_predicted_ms", "content_sha1", "http_status",
                            "ok", "error"])

        def skip_window(cond_, side, pair_id):
            return f"{cond_['scenario_id']}_{side}_p{pair_id}" in seen

        for cond_ in conds:
            reused = load_reuse(cond_, start, count)
            if reused:
                rows = [r for r in reuse_to_rows(cond_, reused)
                        if r["window_id"] not in seen]
                if rows:
                    print(f"[{gname}] {cond_['scenario_id']} reused from P5-B "
                          f"({len(rows)} rows)", flush=True)
                    for row in rows:
                        sink.write(row)
                else:
                    print(f"[{gname}] {cond_['scenario_id']} reuse already recorded",
                          flush=True)
                continue
            print(f"[{gname}] {cond_['scenario_id']} measuring"
                  f" pairs {start}..{start + count - 1}", flush=True)

            def on_window(rec, cond_=cond_):
                sink.write(measured_row(cond_, rec))
                for r in rec.get("requests") or []:
                    req_sink.write({
                        "condition_id": cond_["scenario_id"],
                        "pair_id": rec["pair_id"], "implementation": rec["side"],
                        "queue": r.get("queue"),
                        "prompt_tokens": r.get("prompt_tokens"),
                        "generated_tokens": r.get("generated_tokens"),
                        "ttft_ms": r.get("ttft_ms"), "tpot_ms": r.get("tpot_ms"),
                        "e2e_ms": r.get("e2e_ms"),
                        "server_prompt_ms": r.get("server_prompt_ms"),
                        "server_predicted_ms": r.get("server_predicted_ms"),
                        "content_sha1": r.get("content_sha1"),
                        "http_status": r.get("http_status"), "ok": r.get("ok"),
                        "error": r.get("error"),
                    })

            run_condition(cond_, cfg, gdir / "raw", LOGS, count,
                          port_alloc, work["base_text"], on_window=on_window,
                          pair_start=start, skip_window=skip_window)
            counts[cond_["scenario_id"]] = counts.get(cond_["scenario_id"], 0) + 1
        sink.close()
        req_sink.close()

    man_path = GEN / "run_manifest.json"
    prev = {}
    if args.skip_existing and man_path.exists():
        prev = json.loads(man_path.read_text(encoding="utf-8"))
    merged_groups = dict(prev.get("groups") or {})
    merged_groups.update({k: [c["scenario_id"] for c in v]
                          for k, v in groups.items()})
    man_path.write_text(json.dumps({
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "pairs": max(int(prev.get("pairs") or 0), args.pairs),
        "pair_start": start, "pair_count": count,
        "groups": merged_groups,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
