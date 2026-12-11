"""P5-B formal paired main experiment.

12 workloads: {CPU, CUDA} x {512, 4096} x {np 1, 2, 4}.
Each workload: 5 paired windows, ORIG/OPT alternating order, fresh server per
window, one unrecorded warmup group per server start, one measured group.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from server_runner import (LLAMA, P5, ROOT, load_config, resolve,
                           run_condition)

MAIN = P5 / "main"
RAW = MAIN / "raw"
LOGS = P5 / "logs" / "main"

REQUEST_FIELDS = [
    "request_id", "pair_id", "implementation", "backend", "model",
    "quantization", "kv_type_k", "kv_type_v", "n_threads", "n_threads_batch",
    "n_batch", "n_ubatch", "parallel", "scenario_id", "queue",
    "prompt_tokens", "generated_tokens", "requested_tokens",
    "ttft_ms", "tpot_ms", "e2e_ms", "server_prompt_ms", "server_predicted_ms",
    "content_sha1", "content_chars", "chunk_count", "http_status", "ok",
    "count_mismatch", "error",
]

WINDOW_FIELDS = [
    "window_id", "scenario_id", "pair_id", "pair_order", "implementation",
    "backend", "model", "quantization", "kv_type_k", "kv_type_v",
    "input_length", "parallel", "n_threads", "n_threads_batch", "n_batch",
    "n_ubatch", "ctx_total", "ngl", "flash_attn",
    "total_generated_tokens", "window_wall_time_s",
    "aggregate_output_throughput", "request_throughput",
    "sum_request_decode_tps", "mean_ttft_ms", "mean_tpot_ms", "mean_e2e_ms",
    "valid_requests", "total_requests", "server_startup_s", "warmup_wall_s",
    "peak_rss_mib", "peak_vram_mib", "gpu_util_mean", "gpu_util_max",
    "gpu_power_max_w", "gpu_clock_max_mhz", "cpu_total_mean", "cpu_total_max",
    "bg_cpu_percent", "bg_mem_available_mb", "server_log", "error",
]


def build_scenarios(cfg):
    main = cfg["main"]
    ctx_pol = cfg["context_policy"]
    out = []
    for backend in ("cpu", "cuda"):
        for length in main["input_lengths"]:
            for np_ in main["parallel"]:
                ctx = (ctx_pol["l4096_np4_total"]
                       if length >= 4096 and np_ >= 4 else ctx_pol["default_total"])
                sid = f"{backend}_l{length}_np{np_}"
                out.append({
                    "scenario_id": sid, "backend": backend,
                    "model": main["model"], "quantization": main["quantization"],
                    "kv_type_k": main["kv_type_k"], "kv_type_v": main["kv_type_v"],
                    "flash_attn": main["flash_attn"],
                    "threads": main["threads"],
                    "threads_batch": main["threads_batch"],
                    "n_batch": main["n_batch"], "n_ubatch": main["n_ubatch"],
                    "np": np_, "length": length, "gen": main["generated_tokens"],
                    "ngl": 0 if backend == "cpu" else 99, "ctx": ctx,
                    "prompt_seed": 37 * len(out) + 11,
                })
    return out


def request_row(r):
    return {k: r.get(k) for k in REQUEST_FIELDS}


def window_row(rec):
    cond = rec["condition"]
    resource = rec.get("resource") or {}
    res = {
        "peak_rss_mib": resource.get("rss_max_mb"),
        "peak_vram_mib": resource.get("gpu_mem_max_mib"),
        "gpu_util_mean": resource.get("gpu_util_mean"),
        "gpu_util_max": resource.get("gpu_util_max"),
        "gpu_power_max_w": resource.get("gpu_power_max_w"),
        "gpu_clock_max_mhz": resource.get("gpu_clock_max_mhz"),
        "cpu_total_mean": resource.get("cpu_total_mean"),
        "cpu_total_max": resource.get("cpu_total_max"),
        "bg_cpu_percent": (resource.get("background") or {}).get("cpu_total_percent"),
        "bg_mem_available_mb": (resource.get("background") or {}).get("mem_available_mb"),
    }
    row = {
        "window_id": f"{cond['scenario_id']}_{rec['side']}_p{rec['pair_id']}",
        "scenario_id": cond["scenario_id"],
        "pair_id": rec["pair_id"], "pair_order": rec["side"],
        "implementation": rec["side"], "backend": cond["backend"],
        "model": cond["model"], "quantization": cond.get("quantization"),
        "kv_type_k": cond.get("kv_type_k"), "kv_type_v": cond.get("kv_type_v"),
        "input_length": cond["length"], "parallel": cond["np"],
        "n_threads": cond["threads"], "n_threads_batch": cond["threads_batch"],
        "n_batch": cond.get("n_batch"), "n_ubatch": cond.get("n_ubatch"),
        "ctx_total": cond["ctx"], "ngl": cond.get("ngl"),
        "flash_attn": cond.get("flash_attn"),
        "total_generated_tokens": rec.get("total_generated_tokens"),
        "window_wall_time_s": rec.get("wall_s"),
        "aggregate_output_throughput": rec.get("aggregate_output_throughput"),
        "request_throughput": rec.get("request_throughput"),
        "sum_request_decode_tps": rec.get("sum_request_decode_tps"),
        "mean_ttft_ms": rec.get("mean_ttft_ms"),
        "mean_tpot_ms": rec.get("mean_tpot_ms"),
        "mean_e2e_ms": rec.get("mean_e2e_ms"),
        "valid_requests": rec.get("valid_requests"),
        "total_requests": rec.get("total_requests"),
        "server_startup_s": rec.get("server_startup_s"),
        "warmup_wall_s": (rec.get("warmup") or {}).get("wall_s"),
        "server_log": rec.get("server_log"), "error": rec.get("error"),
        **res,
    }
    return row


class CsvSink:
    def __init__(self, path, fields):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        self.f = open(self.path, "a", newline="", encoding="utf-8")
        self.w = csv.DictWriter(self.f, fieldnames=fields, extrasaction="ignore")
        if new:
            self.w.writeheader()
            self.f.flush()

    def write(self, row):
        self.w.writerow(row)
        self.f.flush()

    def close(self):
        self.f.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--pairs", type=int, default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--pair-start", type=int, default=0,
                    help="first pair id (extension runs append pair ids >= N)")
    ap.add_argument("--port-base", type=int, default=None)
    args = ap.parse_args(argv)

    cfg = load_config()
    if args.config:
        cfg.update(json.loads(Path(args.config).read_text(encoding="utf-8")))
    pairs = args.pairs or cfg["main"]["pairs"]
    work = json.loads((ROOT / "configs" / "p5" / "workload_config.json")
                      .read_text(encoding="utf-8"))
    base_text = work["base_text"]

    scenarios = build_scenarios(cfg)
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        scenarios = [s for s in scenarios
                     if any(k == s["scenario_id"] or k in s["scenario_id"] for k in keys)]

    for d in (RAW, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    req_sink = CsvSink(MAIN / "request_metrics.csv", REQUEST_FIELDS)
    win_sink = CsvSink(MAIN / "window_metrics.csv", WINDOW_FIELDS)
    fail_path = MAIN / "failures.jsonl"
    manifest = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "pairs": pairs, "pair_start": args.pair_start,
        "scenarios": [s["scenario_id"] for s in scenarios],
        "binaries": cfg["binaries"], "models": cfg["models"],
        "upstream_commit": cfg["upstream_commit"],
        "optimization_commit": cfg["optimization_commit"],
    }
    if args.pair_start > 0:
        prev = MAIN / "run_manifest.json"
        if prev.exists():
            hist = MAIN / "history"
            hist.mkdir(parents=True, exist_ok=True)
            dest = hist / f"run_manifest_before_p{args.pair_start}.json"
            dest.write_text(prev.read_text(encoding="utf-8"), encoding="utf-8")
            manifest["extends_manifest"] = dest.name
            try:
                manifest["base_run"] = json.loads(
                    dest.read_text(encoding="utf-8"))
            except Exception:
                pass
    base_port = args.port_base or cfg["generic"]["port_base"]
    port_counter = [base_port]

    def port_alloc():
        port_counter[0] += 1
        if port_counter[0] > base_port + 700:
            port_counter[0] = base_port + 1
        return port_counter[0]

    completed = failed = 0
    t_start = time.time()

    def on_window(rec):
        win_sink.write(window_row(rec))
        for r in rec.get("requests") or []:
            req_sink.write(request_row(r))
        if rec.get("error") or any(not r.get("ok") for r in rec.get("requests") or []):
            with open(fail_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "scenario_id": rec["scenario_id"], "side": rec["side"],
                    "pair_id": rec["pair_id"], "error": rec.get("error"),
                    "invalid_requests": [
                        {"queue": r.get("queue"), "http_status": r.get("http_status"),
                         "prompt_tokens": r.get("prompt_tokens"),
                         "generated_tokens": r.get("generated_tokens"),
                         "error": r.get("error")}
                        for r in rec.get("requests") or [] if not r.get("ok")],
                }, ensure_ascii=False) + "\n")

    for sidx, sc in enumerate(scenarios):
        if args.resume:
            have = sum(1 for p in range(args.pair_start, args.pair_start + pairs)
                       for side in ("orig", "opt")
                       if (RAW / f"{sc['scenario_id']}_{side}_p{p}.json").exists())
            if have >= 2 * pairs:
                print(f"[{sidx+1}/{len(scenarios)}] {sc['scenario_id']} complete, skip",
                      flush=True)
                continue
        print(f"[{sidx+1}/{len(scenarios)}] {sc['scenario_id']} "
              f"ctx={sc['ctx']} np={sc['np']} l={sc['length']}", flush=True)
        windows = run_condition(sc, cfg, RAW, LOGS, pairs, port_alloc,
                                base_text, on_window=on_window,
                                pair_start=args.pair_start)
        completed += sum(1 for w in windows if not w.get("error"))
        failed += sum(1 for w in windows if w.get("error"))

    manifest.update({
        "completed": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "elapsed_s": time.time() - t_start,
        "windows_completed": completed, "windows_failed": failed,
    })
    (MAIN / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    req_sink.close()
    win_sink.close()
    print(f"done windows={completed} failed={failed} elapsed={time.time()-t_start:.0f}s",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
