import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

from p4_common import (ROOT, LLAMA, LlamaServer, MODELS, ResourceSampler,
                       make_prompt, result_row, run_concurrent, tokenize)

P4 = ROOT / "results" / "p4"
E7 = P4 / "e7"
RAW = E7 / "raw"
PROC = E7 / "processed"
LOGS = E7 / "logs"
TMP = P4 / "tmp"

MODEL_PATHS = {
    "q4": MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf",
    "q8": MODELS / "p3" / "Qwen3-1.7B" / "gguf" / "Qwen3-1.7B-Q8_0.gguf",
}

BASE_TEXT = (
    "The quick brown fox jumps over the lazy dog. In a distant valley, engineers measured "
    "latency, throughput, and energy while autumn leaves fell. 机器学习推理性能取决于线程调度、"
    "内存带宽与缓存局部性。The model processes tokens sequentially, and each layer transforms "
    "hidden states with attention and feed-forward networks. 基准测试必须固定输入长度、生成长度、"
    "线程数与卸载配置，并记录环境温度与频率。A reproducible experiment repeats warmups and "
    "interleaves conditions to reduce drift from background load. 数据采集包括每核利用率、"
    "进程常驻内存、显卡显存与功耗。"
)

CTX = 16384


def scenarios(threads, tb):
    out = []
    for backend in ("cpu", "cuda"):
        for np_ in (1, 4):
            out.append({
                "scenario_id": f"{backend}_np{np_}_l512",
                "backend": backend, "np": np_, "length": 512, "model_key": "q4",
                "threads": threads, "tb": tb, "n_predict": 128,
                "ngl": 0 if backend == "cpu" else 99,
            })
        out.append({
            "scenario_id": f"{backend}_np1_l4096",
            "backend": backend, "np": 1, "length": 4096, "model_key": "q4",
            "threads": threads, "tb": tb, "n_predict": 128,
            "ngl": 0 if backend == "cpu" else 99,
        })
        out.append({
            "scenario_id": f"{backend}_np1_l512_q8",
            "backend": backend, "np": 1, "length": 512, "model_key": "q8",
            "threads": threads, "tb": tb, "n_predict": 128,
            "ngl": 0 if backend == "cpu" else 99,
        })
    return out


def run_round(server, sc, base_ids, side, rep, warmup, out_path):
    toks = [make_prompt(base_ids, sc["length"], seed=4441 * rep + 211 * q + 53)
            for q in range(sc["np"])]
    n_predict = 16 if warmup else sc["n_predict"]
    sampler = ResourceSampler(server.proc.pid, workdir=TMP).start()
    try:
        results, wall_s = run_concurrent(server.port, toks, n_predict=n_predict, timeout=1800)
    finally:
        res = sampler.stop()
    rows = []
    for i, (status, obj, wall_ms) in enumerate(results):
        row = result_row(sc["scenario_id"], rep, status, obj, wall_ms)
        content = (obj or {}).get("content") or ""
        row.update({"side": side, "queue": i,
                    "phase": "warmup" if warmup else "run",
                    "content_sha1": hashlib.sha1(content.encode("utf-8")).hexdigest(),
                    "content_chars": len(content),
                    "content": content[:2000],
                    "server_log": str(server.log_path)})
        rows.append(row)
    payload = {
        "scenario": sc, "side": side, "rep": rep, "warmup": warmup,
        "wall_s": wall_s, "server_args": server.base_args(),
        "server_startup_s": server.startup_s, "resource": res, "requests": rows,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig-cpu", default=str(LLAMA / "build-cpu"))
    ap.add_argument("--orig-cuda", default=str(LLAMA / "build-cuda"))
    ap.add_argument("--opt-cpu", default=str(LLAMA / "build-p4-cpu"))
    ap.add_argument("--opt-cuda", default=str(LLAMA / "build-p4-cuda"))
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--warmups", type=int, default=2)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--threads-batch", type=int, default=16)
    ap.add_argument("--port-base", type=int, default=18700)
    ap.add_argument("--only", default=None)
    args = ap.parse_args(argv)

    for d in (RAW, PROC, LOGS, TMP):
        d.mkdir(parents=True, exist_ok=True)

    scs = scenarios(args.threads, args.threads_batch)
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        scs = [s for s in scs if any(k in s["scenario_id"] for k in keys)]

    manifest = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "reps": args.reps, "warmups": args.warmups, "ctx": CTX,
        "orig_cpu": args.orig_cpu, "orig_cuda": args.orig_cuda,
        "opt_cpu": args.opt_cpu, "opt_cuda": args.opt_cuda,
        "scenarios": scs,
    }
    all_rows = []
    failures = []
    for sidx, sc in enumerate(scs):
        base_port = args.port_base + 10 * sidx
        model = MODEL_PATHS[sc["model_key"]]
        extra = ["-np", str(sc["np"]), "-t", str(sc["threads"]),
                 "-tb", str(sc["tb"]), "-ngl", str(sc["ngl"])]
        build_dir_orig = args.orig_cpu if sc["backend"] == "cpu" else args.orig_cuda
        build_dir_opt = args.opt_cpu if sc["backend"] == "cpu" else args.opt_cuda

        def make_server(side, port, tag):
            build_dir = build_dir_orig if side == "orig" else build_dir_opt
            return LlamaServer(build=sc["backend"], model=model, port=port,
                               extra_args=extra, ctx=CTX, log_dir=LOGS,
                               tag=f"{tag}_{sc['scenario_id']}", build_dir=build_dir)

        print(f"[{sidx+1}/{len(scs)}] {sc['scenario_id']}", flush=True)
        base_ids = None
        try:
            # scenario-level warmups: two warmup rounds per side
            for side, port in (("orig", base_port), ("opt", base_port + 1)):
                srv = make_server(side, port, "warm")
                srv.start()
                try:
                    if base_ids is None:
                        base_ids = tokenize(port, BASE_TEXT)
                    for w in range(args.warmups):
                        p = run_round(srv, sc, base_ids, side, w, True,
                                      RAW / f"{sc['scenario_id']}_{side}_warmup{w}.json")
                        print(f"    warmup {side}{w} wall={p['wall_s']:.2f}s", flush=True)
                finally:
                    srv.stop()

            # measured reps: interleaved order, one fresh server per side per rep
            for rep in range(args.reps):
                order = ("orig", "opt") if rep % 2 == 0 else ("opt", "orig")
                for k, side in enumerate(order):
                    port = base_port + 2 + 10 * rep + k
                    srv = make_server(side, port, f"r{rep}")
                    srv.start()
                    try:
                        p = run_round(srv, sc, base_ids, side, rep, False,
                                      RAW / f"{sc['scenario_id']}_{side}_run{rep}.json")
                    finally:
                        srv.stop()
                    oks = [r for r in p["requests"] if r["ok"]]
                    tps = sum(r["n_predicted"] or 0 for r in oks) / p["wall_s"] if p["wall_s"] else 0
                    print(f"    rep{rep} {side} ok={len(oks)}/{len(p['requests'])} "
                          f"wall={p['wall_s']:.2f}s total_tps={tps:.2f}", flush=True)
                    all_rows.extend(p["requests"])
        except Exception as e:
            msg = f"{sc['scenario_id']}: {e!r}"
            print(f"    FAILED {msg}", flush=True)
            failures.append(msg)

    manifest["completed"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    manifest["requests"] = len(all_rows)
    manifest["failures"] = failures
    (RAW / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"done scenarios={len(scs)} requests={len(all_rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
