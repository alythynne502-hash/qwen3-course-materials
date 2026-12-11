"""P5-F sustained concurrency and dynamic continuous batching.

CPU: 20 consecutive request groups per side, one server per side.
CUDA: 5 consecutive groups per side (functional stability).
Dynamic: staggered requests with different lengths on the diagnostic build,
with LLAMA_POOL_DIAG lines parsed to confirm thread-pool routing.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from resource_monitor import start_sampler
from server_runner import (P5, ROOT, ServerRunner, get_base_ids, load_config,
                           make_prompt, resolve, run_group, stream_completion)
from verify_ubatch_semantics import parse_pool_text, read_segment, summarize_pool

STAB = P5 / "stability"
RAW = STAB / "raw"
LOGS = P5 / "logs" / "stability"
DIAG_BUILD = ROOT.parent / "llama-p5-diag" / "build-diag"


def round_row(rec, side, backend, rnd):
    res = rec.get("resource") or {}
    return {
        "phase": "sustained", "backend": backend, "implementation": side,
        "round": rnd, "requests": rec.get("total_requests"),
        "valid_requests": rec.get("valid_requests"),
        "total_generated_tokens": rec.get("total_generated_tokens"),
        "wall_s": rec.get("wall_s"),
        "aggregate_output_throughput": rec.get("aggregate_output_throughput"),
        "mean_ttft_ms": rec.get("mean_ttft_ms"),
        "mean_tpot_ms": rec.get("mean_tpot_ms"),
        "mean_e2e_ms": rec.get("mean_e2e_ms"),
        "rss_max_mb": res.get("rss_max_mb"),
        "gpu_mem_max_mib": res.get("gpu_mem_max_mib"),
        "gpu_util_mean": res.get("gpu_util_mean"),
        "gpu_temp_max_c": res.get("gpu_temp_max_c"),
        "gpu_power_max_w": res.get("gpu_power_max_w"),
        "gpu_clock_max_mhz": res.get("gpu_clock_max_mhz"),
        "cpu_total_mean": res.get("cpu_total_mean"),
        "cpu_freq_mhz_mean": res.get("cpu_freq_mhz_mean"),
        "cpu_thermal_zone_c_max": res.get("cpu_thermal_zone_c_max"),
        "bg_cpu_percent": (res.get("background") or {}).get("cpu_total_percent"),
        "bg_mem_available_mb": (res.get("background") or {}).get("mem_available_mb"),
        "error": rec.get("error"),
    }


def run_sustained(cfg, work, backend, rounds, port_base, tag):
    main = cfg["main"]
    model = resolve(cfg["models"][main["model"]])
    cond = {
        "scenario_id": f"stab_{backend}", "backend": backend,
        "model": main["model"], "quantization": main["quantization"],
        "kv_type_k": main["kv_type_k"], "kv_type_v": main["kv_type_v"],
        "flash_attn": main["flash_attn"], "threads": 8, "threads_batch": 16,
        "n_batch": 2048, "n_ubatch": 512, "np": 4, "length": 512, "gen": 128,
        "ngl": 0 if backend == "cpu" else 99, "ctx": 16384, "prompt_seed": 77,
    }
    rows, raw = [], []
    for side_idx, side in enumerate(("orig", "opt")):
        build = resolve(cfg["binaries"][side][backend])
        args = ["-np", "4", "-t", "8", "-tb", "16", "-ngl", str(cond["ngl"]),
                "-b", "2048", "-ub", "512", "-fa", "on"]
        srv = ServerRunner(build, model, port_base + side_idx, args, 16384,
                           LOGS, tag=f"{tag}_{side}")
        try:
            srv.start()
            ids = get_base_ids(srv, main["model"], work["base_text"])
            warm = [make_prompt(ids, 512, seed=90000 + 101 * q) for q in range(4)]
            run_group(srv.port, warm, 16, timeout=900)
            for rnd in range(rounds):
                toks = [make_prompt(ids, 512, seed=91000 + 101 * q + 1000 * rnd)
                        for q in range(4)]
                sampler = start_sampler(srv.proc.pid)
                try:
                    res, wall = run_group(srv.port, toks, 128, timeout=1800)
                finally:
                    res_sum = sampler.stop()
                reqs = []
                for q, r in enumerate(res):
                    tl = r.get("timings") or {}
                    n = tl.get("predicted_n") or 0
                    e2e = ((r.get("completion_time", 0) -
                            r.get("client_send_time", 0)) * 1000.0)
                    ttft = ((r.get("first_token_time", 0) -
                             r.get("client_send_time", 0)) * 1000.0)
                    tpot = tl.get("predicted_per_token_ms")
                    reqs.append({
                        "queue": q, "http_status": r.get("http_status"),
                        "predicted_n": n, "prompt_n": tl.get("prompt_n"),
                        "ttft_ms": ttft, "tpot_ms": tpot, "e2e_ms": e2e,
                        "content_sha1": __import__("hashlib").sha1(
                            (r.get("content") or "").encode()).hexdigest(),
                        "error": r.get("error")})
                total = sum(x["predicted_n"] or 0 for x in reqs)
                oks = [x for x in reqs if x["http_status"] == 200]
                mean = lambda xs: sum(xs) / len(xs) if xs else None
                rec = {
                    "round": rnd, "wall_s": wall, "resource": res_sum,
                    "total_generated_tokens": total, "valid_requests": len(oks),
                    "total_requests": 4,
                    "aggregate_output_throughput": total / wall if wall else None,
                    "requests": reqs,
                    "mean_ttft_ms": mean([x["ttft_ms"] for x in oks]),
                    "mean_tpot_ms": mean([x["tpot_ms"] for x in oks
                                          if x["tpot_ms"] is not None]),
                    "mean_e2e_ms": mean([x["e2e_ms"] for x in oks]),
                    "error": None,
                }
                rows.append(round_row(rec, side, backend, rnd))
                raw.append(rec)
                print(f"  {backend}/{side} round {rnd}: {total} tok in "
                      f"{wall:.1f}s = {total/wall:.2f} t/s "
                      f"rss={res_sum.get('rss_max_mb')}", flush=True)
        except Exception as e:
            rows.append({"phase": "sustained", "backend": backend,
                         "implementation": side, "round": -1,
                         "error": repr(e)})
        finally:
            srv.stop()
    return rows, raw


def run_dynamic(cfg, work, port):
    base_text = work["base_text"]
    plan = [
        {"length": 128, "gen": 32, "delay": 0.0, "id": "short-a"},
        {"length": 128, "gen": 32, "delay": 0.3, "id": "short-b"},
        {"length": 1024, "gen": 128, "delay": 0.6, "id": "long-a"},
        {"length": 1024, "gen": 128, "delay": 0.9, "id": "long-b"},
    ]
    model = resolve(cfg["models"]["qwen3-1.7b-q4_k_m"])
    srv = ServerRunner(DIAG_BUILD, model, port,
                       ["-np", "4", "-t", "8", "-tb", "16", "-ngl", "0",
                        "-b", "2048", "-ub", "512", "-fa", "on"],
                       16384, LOGS, tag="dynamic_diag",
                       env_extra={"LLAMA_POOL_DIAG": "1"})
    out = {"plan": plan, "requests": [], "pool_summary": None}
    try:
        srv.start()
        ids = get_base_ids(srv, "qwen3-1.7b-q4_k_m", base_text)
        offset = srv.log_path.stat().st_size
        import threading
        res = [None] * len(plan)
        barrier = threading.Barrier(len(plan))

        def worker(i, it):
            barrier.wait()
            time.sleep(it["delay"])
            toks = make_prompt(ids, it["length"], seed=9500 + i)
            try:
                res[i] = stream_completion(srv.port, toks, it["gen"],
                                           timeout=1800)
            except Exception as e:
                res[i] = {"error": repr(e), "http_status": None}

        ths = [threading.Thread(target=worker, args=(i, it))
               for i, it in enumerate(plan)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        time.sleep(0.3)
        text, _ = read_segment(srv.log_path, offset)
        pool, _ = parse_pool_text(text)
        out["pool_summary"] = summarize_pool(pool)
        for i, it in enumerate(plan):
            r = res[i] or {}
            tl = r.get("timings") or {}
            out["requests"].append({
                "id": it["id"], "length": it["length"], "gen": it["gen"],
                "delay_s": it["delay"], "http_status": r.get("http_status"),
                "predicted_n": tl.get("predicted_n"),
                "prompt_n": tl.get("prompt_n"),
                "content_chars": len(r.get("content") or ""),
                "error": r.get("error"),
            })
    except Exception as e:
        out["error"] = repr(e)
    finally:
        srv.stop()
        out["log"] = str(srv.log_path)
    (STAB / "raw" / "dynamic.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpu-rounds", type=int, default=20)
    ap.add_argument("--cuda-rounds", type=int, default=5)
    ap.add_argument("--only", default=None)
    args = ap.parse_args(argv)
    cfg = load_config()
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    for d in (RAW, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    req_fields = ["phase", "backend", "implementation", "round", "requests",
                  "valid_requests", "total_generated_tokens", "wall_s",
                  "aggregate_output_throughput", "mean_ttft_ms", "mean_tpot_ms",
                  "mean_e2e_ms", "rss_max_mb", "gpu_mem_max_mib",
                  "gpu_util_mean", "gpu_temp_max_c", "gpu_power_max_w",
                  "gpu_clock_max_mhz", "cpu_total_mean", "cpu_freq_mhz_mean",
                  "cpu_thermal_zone_c_max", "bg_cpu_percent",
                  "bg_mem_available_mb", "error"]
    req_sink = open(STAB / "request_metrics.csv", "w", newline="",
                    encoding="utf-8")
    req_w = csv.DictWriter(req_sink, fieldnames=req_fields)
    req_w.writeheader()
    res_fields = ["phase", "backend", "implementation", "round", "rss_max_mb",
                  "gpu_mem_max_mib", "gpu_util_mean", "gpu_temp_max_c",
                  "gpu_power_max_w", "gpu_clock_max_mhz", "cpu_total_mean",
                  "cpu_total_max", "cpu_freq_mhz_mean", "cpu_thermal_zone_c_max",
                  "bg_cpu_percent", "bg_mem_available_mb", "error"]
    res_sink = open(STAB / "resource_metrics.csv", "w", newline="",
                    encoding="utf-8")
    res_w = csv.DictWriter(res_sink, fieldnames=res_fields)
    res_w.writeheader()

    summary = {}
    stages = []
    if not args.only or "cpu" in args.only:
        stages.append(("cpu", lambda: run_sustained(cfg, work, "cpu",
                                                    args.cpu_rounds, 19980,
                                                    "stab_cpu")))
    if not args.only or "cuda" in args.only:
        stages.append(("cuda", lambda: run_sustained(cfg, work, "cuda",
                                                     args.cuda_rounds, 19982,
                                                     "stab_cuda")))
    for name, fn in stages:
        print(f"[stability:{name}]", flush=True)
        rows, raw = fn()
        for r in rows:
            req_w.writerow(r)
            res_w.writerow({k: r.get(k) for k in res_fields})
        if name != "dynamic":
            (RAW / f"{name}_rounds.json").write_text(
                json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
        summary[name] = rows
    if not args.only or "dynamic" in args.only:
        print("[stability:dynamic]", flush=True)
        summary["dynamic"] = run_dynamic(cfg, work, 19984)
    req_sink.close()
    res_sink.close()
    (STAB / "summary.json").write_text(
        json.dumps({"generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "cpu_rounds": args.cpu_rounds,
                    "cuda_rounds": args.cuda_rounds,
                    "summary": summary}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
