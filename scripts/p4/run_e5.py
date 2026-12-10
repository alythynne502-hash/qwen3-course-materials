import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

from p4_common import (ROOT, LlamaServer, MODELS, ResourceSampler, make_prompt,
                       result_row, run_concurrent, tokenize)

P4 = ROOT / "results" / "p4"
E5 = P4 / "e5"
RAW = E5 / "raw"
PROC = E5 / "processed"
LOGS = E5 / "logs"
TMP = P4 / "tmp"
Q4 = MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"

BASE_TEXT = (
    "The quick brown fox jumps over the lazy dog. In a distant valley, engineers measured "
    "latency, throughput, and energy while autumn leaves fell. 机器学习推理性能取决于线程调度、"
    "内存带宽与缓存局部性。The model processes tokens sequentially, and each layer transforms "
    "hidden states with attention and feed-forward networks. 基准测试必须固定输入长度、生成长度、"
    "线程数与卸载配置，并记录环境温度与频率。A reproducible experiment repeats warmups and "
    "interleaves conditions to reduce drift from background load. 数据采集包括每核利用率、"
    "进程常驻内存、显卡显存与功耗。"
)

CTX = 32768


def base_args(backend, np_, threads, tb, b, ub):
    a = ["-np", str(np_), "-t", str(threads), "-tb", str(tb), "-b", str(b), "-ub", str(ub)]
    a += ["-ngl", "0" if backend == "cpu" else "99"]
    return a


def core_configs(threads, tb):
    out = []
    for backend in ("cpu", "cuda"):
        for np_ in (1, 2, 4):
            for length in (512, 4096):
                out.append({
                    "config_id": f"core_{backend}_c{np_}_l{length}",
                    "suite": "core", "backend": backend, "np": np_,
                    "length": length, "b": 2048, "ub": 512,
                    "threads": threads, "tb": tb, "n_predict": 128,
                })
    return out


def batch_configs(threads, tb):
    out = []
    for backend in ("cpu", "cuda"):
        for b, ub in ((2048, 1024), (512, 128)):
            out.append({
                "config_id": f"batch_{backend}_b{b}_ub{ub}_c4_l512",
                "suite": "batch", "backend": backend, "np": 4,
                "length": 512, "b": b, "ub": ub,
                "threads": threads, "tb": tb, "n_predict": 128,
            })
    return out


def c1_configs():
    out = []
    for name, t, tb in (("X_t8_tb16", 8, 16), ("Y_t16_tb8", 16, 8),
                        ("NONE_t8", 8, 8), ("BOTH16", 16, 16)):
        out.append({
            "config_id": f"C1_{name}_c4_l512",
            "suite": "c1", "backend": "cpu", "np": 4,
            "length": 512, "b": 2048, "ub": 512,
            "threads": t, "tb": tb, "n_predict": 128,
        })
    return out


def run_round(server, cfg, base_ids, rep, warmup, out_path):
    toks = []
    for q in range(cfg["np"]):
        toks.append(make_prompt(base_ids, cfg["length"], seed=7919 * rep + 131 * q + 17))
    n_predict = 16 if warmup else cfg["n_predict"]
    sampler = ResourceSampler(server.proc.pid, workdir=TMP).start()
    try:
        results, wall_s = run_concurrent(server.port, toks, n_predict=n_predict, timeout=1800)
    finally:
        res = sampler.stop()
    rows = []
    for i, (status, obj, wall_ms) in enumerate(results):
        r = result_row(cfg["config_id"], rep, status, obj, wall_ms)
        r.update({"queue": i, "phase": "warmup" if warmup else "run",
                  "n_predict_requested": n_predict})
        rows.append(r)
    payload = {
        "config": cfg,
        "rep": rep,
        "warmup": warmup,
        "wall_s": wall_s,
        "server_args": server.base_args(),
        "server_startup_s": server.startup_s,
        "server_log": str(server.log_path),
        "resource": res,
        "requests": rows,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="all", choices=["core", "batch", "c1", "all"])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--warmups", type=int, default=2)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--threads-batch", type=int, default=16)
    ap.add_argument("--port-base", type=int, default=18400)
    ap.add_argument("--shuffle-seed", type=int, default=20261209)
    ap.add_argument("--only", default=None,
                    help="comma separated config_id substrings to keep")
    ap.add_argument("--rep-offset", type=int, default=0,
                    help="start measured reps at this index (append mode)")
    ap.add_argument("--manifest-suffix", default="", help="suffix for manifest filename")
    args = ap.parse_args(argv)

    for d in (RAW, PROC, LOGS, TMP):
        d.mkdir(parents=True, exist_ok=True)

    cfgs = []
    if args.suite in ("core", "all"):
        cfgs += core_configs(args.threads, args.threads_batch)
    if args.suite in ("batch", "all"):
        cfgs += batch_configs(args.threads, args.threads_batch)
    if args.suite in ("c1", "all"):
        cfgs += c1_configs()
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        cfgs = [c for c in cfgs if any(k in c["config_id"] for k in keys)]
    random.Random(args.shuffle_seed).shuffle(cfgs)

    manifest = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "reps": args.reps, "warmups": args.warmups, "ctx": CTX,
        "order": [c["config_id"] for c in cfgs], "configs": cfgs,
    }
    all_rows = []
    failures = []
    for idx, cfg in enumerate(cfgs):
        port = args.port_base + idx
        extra = base_args(cfg["backend"], cfg["np"], cfg["threads"], cfg["tb"],
                          cfg["b"], cfg["ub"])
        server = LlamaServer(build=cfg["backend"], model=Q4, port=port,
                             extra_args=extra, ctx=CTX, log_dir=LOGS,
                             tag=cfg["config_id"])
        print(f"[{idx+1}/{len(cfgs)}] {cfg['config_id']} port={port}", flush=True)
        try:
            server.start()
            base_ids = tokenize(port, BASE_TEXT)
            for w in range(args.warmups):
                p = run_round(server, cfg, base_ids, w, True,
                              RAW / f"{cfg['config_id']}_warmup{w}.json")
                print(f"    warmup{w} wall={p['wall_s']:.2f}s", flush=True)
            for rep in range(args.reps):
                ridx = rep + args.rep_offset
                p = run_round(server, cfg, base_ids, ridx, False,
                              RAW / f"{cfg['config_id']}_run{ridx}.json")
                oks = [r for r in p["requests"] if r["ok"]]
                tps = sum(r["n_predicted"] or 0 for r in oks) / p["wall_s"] if p["wall_s"] else 0
                print(f"    rep{ridx} ok={len(oks)}/{len(p['requests'])} wall={p['wall_s']:.2f}s "
                      f"total_tps={tps:.2f}", flush=True)
                all_rows.extend(p["requests"])
        except Exception as e:
            msg = f"{cfg['config_id']}: {e!r}"
            print(f"    FAILED {msg}", flush=True)
            failures.append(msg)
        finally:
            server.stop()

    manifest["completed"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    manifest["requests"] = len(all_rows)
    manifest["failures"] = failures
    (RAW / f"run_manifest{args.manifest_suffix}.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"done configs={len(cfgs)} requests={len(all_rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
